#!/usr/bin/env python3
# Crypto Paper Agent v4: Binance public Spot market data; simulated trades only.
import os
import sys
import time
import json
from pathlib import Path
from datetime import datetime, timezone

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
WALLET = DATA / "wallet.json"
SIGNALS = DATA / "signals.json"

INITIAL_CASH_USD = float(os.getenv("INITIAL_CASH_USD", "1000"))
MAX_POS = int(os.getenv("MAX_OPEN_POSITIONS", "5"))
SL = float(os.getenv("STOP_LOSS_PCT", "4")) / 100
TP = float(os.getenv("TAKE_PROFIT_PCT", "8")) / 100
COST = float(os.getenv("COST_PER_SIDE", "0.005"))
MIN_VOL = float(os.getenv("MIN_QUOTE_VOLUME_USDT", "1000000"))
MAX_UNIVERSE = int(os.getenv("MAX_UNIVERSE", "150"))
MIN_SCORE = int(os.getenv("MIN_SIGNAL_SCORE", "72"))
MAX_SIGNALS = int(os.getenv("MAX_SIGNALS", "30"))

# Prevent automatic entries after an unusually sharp short-term move.
MAX_ENTRY_RET15_PCT = float(os.getenv("MAX_ENTRY_RET15_PCT", "3.0"))
MAX_ENTRY_RET30_PCT = float(os.getenv("MAX_ENTRY_RET30_PCT", "6.0"))
MAX_ENTRY_CHANGE24_PCT = float(os.getenv("MAX_ENTRY_CHANGE24_PCT", "35.0"))
MAX_POSITION_EQUITY_PCT = float(os.getenv("MAX_POSITION_EQUITY_PCT", "20")) / 100

BASES = [
    "https://data-api.binance.vision",
    "https://api1.binance.com",
    "https://api2.binance.com",
    "https://api3.binance.com",
    "https://api.binance.com",
]
S = requests.Session()
S.headers["User-Agent"] = "CryptoPaperAgent/4.0"

# Stablecoins, fiat-linked assets, tokenized commodities and known tokenized securities.
EXCLUDED_BASES = {
    # Stablecoins / fiat-linked
    "USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "UST", "USTC",
    "EUR", "GBP", "AUD", "BRL", "TRY", "RUB", "UAH", "BIDR", "IDRT",
    "USDE", "USDD", "PYUSD", "EURC", "EURI", "AEUR", "USD1", "RWUSD",
    "USDS", "USDT", "USTB", "USDJ", "USDX", "USDF",
    # Tokenized commodities / precious metals
    "PAXG", "XAUT", "KAU", "KAG",
    # Tokenized equities / indices
    "GOOGLB", "MSTRB", "COINB", "TSLAB", "AAPL", "AMZNB", "NVDA",
    "MSFT", "META", "QQQ", "SP500", "SOXSB", "MUB",
}
LEVERAGED_SUFFIXES = ("UP", "DOWN", "BULL", "BEAR")
EXCLUDED_SYMBOLS = {
    "EURUSDT", "PAXGUSDT", "XAUTUSDT", "GOOGLBUSDT", "MSTRBUSDT",
    "COINBUSDT", "TSLABUSDT", "SOXSBUSDT", "RWUSDUSDT", "USD1USDT",
    "MUBUSDT",
}

def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

def api(path, params=None):
    errors = []
    for base in BASES:
        try:
            response = S.get(base + path, params=params or {}, timeout=15)
            if response.status_code in (418, 429):
                errors.append(f"{base} HTTP {response.status_code}")
                continue
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            errors.append(f"{base}: {exc}")
    raise RuntimeError("Binance API unavailable: " + " | ".join(errors[-3:]))

def fx_rate():
    try:
        response = S.get("https://open.er-api.com/v6/latest/USD", timeout=15)
        response.raise_for_status()
        rate = float(response.json()["rates"]["IDR"])
        if rate > 1000:
            return rate
    except Exception as exc:
        print("[WARN] FX fallback:", exc, file=sys.stderr)
    return float(os.getenv("USD_IDR_FALLBACK", "16000"))

def load(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        try:
            path.rename(path.with_suffix(path.suffix + ".corrupt"))
        except OSError:
            pass
        return default

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp_path.replace(path)

def default_wallet(rate):
    initial_idr = round(INITIAL_CASH_USD * rate, 2)
    stamp = now()
    return {
        "schema_version": 2,
        "currency": "IDR",
        "initial_cash_usd": INITIAL_CASH_USD,
        "initial_usd_idr": round(rate, 2),
        "initial_cash_idr": initial_idr,
        "cash_idr": initial_idr,
        "positions": [],
        "trades": [],
        "equity_history": [],
        "created_at": stamp,
        "updated_at": stamp,
        "last_run": None,
    }

def ema(values, period):
    alpha = 2 / (period + 1)
    output = [values[0]]
    for value in values[1:]:
        output.append(alpha * value + (1 - alpha) * output[-1])
    return output

def rsi(values, period=14):
    differences = [values[i] - values[i - 1] for i in range(1, len(values))]
    recent = differences[-period:]
    if not recent:
        return 50.0
    divisor = len(recent)
    gains = sum(max(value, 0) for value in recent) / divisor
    losses = sum(max(-value, 0) for value in recent) / divisor
    if losses == 0:
        return 100.0 if gains else 50.0
    return 100 - 100 / (1 + gains / losses)

def universe():
    info = api("/api/v3/exchangeInfo")
    tickers = api("/api/v3/ticker/24hr")
    allowed = {}

    for item in info.get("symbols", []):
        if (
            item.get("status") == "TRADING"
            and item.get("quoteAsset") == "USDT"
            and item.get("isSpotTradingAllowed", True)
            and item.get("quoteOrderQtyMarketAllowed", True) is not False
        ):
            allowed[item["symbol"]] = item

    rows = []
    for ticker in tickers:
        symbol = ticker.get("symbol", "")
        meta = allowed.get(symbol)
        if not meta or symbol in EXCLUDED_SYMBOLS:
            continue

        base = meta.get("baseAsset", "")
        if base in EXCLUDED_BASES:
            continue
        if any(base.endswith(suffix) for suffix in LEVERAGED_SUFFIXES):
            continue

        # Common Binance tokenized-security naming convention.
        if base.endswith("B") and base[:-1] in {
            "GOOGL", "MSTR", "COIN", "TSLA", "AAPL", "AMZN",
            "MSFT", "META", "NVDA", "QQQ", "SP500",
        }:
            continue

        try:
            quote_volume = float(ticker["quoteVolume"])
            last_price = float(ticker["lastPrice"])
            if quote_volume >= MIN_VOL and last_price > 0:
                rows.append({
                    "symbol": symbol,
                    "quote_volume": quote_volume,
                    "change24": float(ticker["priceChangePercent"]),
                    "last": last_price,
                })
        except (ValueError, KeyError, TypeError):
            continue

    return sorted(rows, key=lambda row: row["quote_volume"], reverse=True)[:MAX_UNIVERSE]

def analyze(ticker, rate):
    raw = api("/api/v3/klines", {
        "symbol": ticker["symbol"],
        "interval": "5m",
        "limit": 121,
    })
    # Binance includes the currently forming candle as the final row.
    # Drop it so signals use only completed 5-minute candles.
    if len(raw) > 1:
        raw = raw[:-1]
    if len(raw) < 60:
        return None

    high = [float(row[2]) for row in raw]
    close = [float(row[4]) for row in raw]
    volume = [float(row[5]) for row in raw]
    quote_volume = [float(row[7]) for row in raw]
    taker_buy_quote = [float(row[10]) for row in raw]

    price = close[-1]
    e9 = ema(close, 9)
    e21 = ema(close, 21)
    e50 = ema(close, 50)
    avg_volume = sum(volume[-21:-1]) / 20 or 1
    rvol = volume[-1] / avg_volume
    buy_pressure = (
        taker_buy_quote[-1] / quote_volume[-1]
        if quote_volume[-1] else 0.5
    )
    momentum = rsi(close)
    ret15 = price / close[-4] - 1
    ret30 = price / close[-7] - 1
    breakout = price > max(high[-21:-1])

    checks = [
        (price > e9[-1], 8, "Harga di atas EMA9"),
        (e9[-1] > e21[-1], 12, "EMA9 > EMA21"),
        (e21[-1] > e50[-1], 8, "EMA21 > EMA50"),
        (48 <= momentum <= 70, 10, "RSI momentum"),
        (rvol >= 1.5, 14, "RVOL tinggi"),
        (buy_pressure >= 0.55, 12, "Taker buy dominan"),
        (ret15 > 0.002, 8, "Momentum 15m positif"),
        (ret30 > 0.004, 8, "Momentum 30m positif"),
        (breakout, 12, "Breakout high 20 candle"),
        (ticker["change24"] > -8, 4, "Perubahan 24h tidak terlalu lemah"),
    ]
    score = min(sum(points for passed, points, _ in checks if passed), 100)

    overextended_reasons = []
    if ret15 * 100 > MAX_ENTRY_RET15_PCT:
        overextended_reasons.append(
            f"Kenaikan 15m {ret15 * 100:.2f}% melewati batas entry"
        )
    if ret30 * 100 > MAX_ENTRY_RET30_PCT:
        overextended_reasons.append(
            f"Kenaikan 30m {ret30 * 100:.2f}% melewati batas entry"
        )
    if ticker["change24"] > MAX_ENTRY_CHANGE24_PCT:
        overextended_reasons.append(
            f"Kenaikan 24h {ticker['change24']:.2f}% terlalu tinggi untuk entry otomatis"
        )

    if overextended_reasons:
        status = "WATCH - JANGAN KEJAR"
    elif score >= MIN_SCORE:
        status = "SETUP KUAT"
    else:
        status = "WATCH"

    return {
        "symbol": ticker["symbol"],
        "score": score,
        "status": status,
        "price_usdt": price,
        "price_idr": price * rate,
        "change_24h_pct": ticker["change24"],
        "rsi_5m": round(momentum, 2),
        "rvol": round(rvol, 2),
        "buy_pressure_pct": round(buy_pressure * 100, 1),
        "return_15m_pct": round(ret15 * 100, 3),
        "return_30m_pct": round(ret30 * 100, 3),
        "reasons": [message for passed, _, message in checks if passed] + overextended_reasons,
        "analyzed_at": now(),
    }

def prices(symbols):
    if not symbols:
        return {}
    wanted = set(symbols)
    result = api("/api/v3/ticker/price")
    return {
        item["symbol"]: float(item["price"])
        for item in result
        if item["symbol"] in wanted
    }

def equity(wallet, price_map, rate):
    # Liquidation estimate: current market value less the estimated exit fee.
    market_value = 0.0
    for position in wallet["positions"]:
        mark_price = price_map.get(
            position["symbol"],
            position.get("last_price_usdt", position["entry_price_usdt"]),
        )
        market_value += (
            position["quantity"] * mark_price * rate * (1 - COST)
        )
    return float(wallet["cash_idr"]) + market_value

def close_position(wallet, position, price, rate, reason):
    gross = position["quantity"] * price * rate
    proceeds = gross * (1 - COST)
    wallet["cash_idr"] += proceeds
    pnl = proceeds - position["entry_total_idr"]
    wallet["trades"].append({
        "symbol": position["symbol"],
        "opened_at": position["opened_at"],
        "closed_at": now(),
        "entry_price_usdt": position["entry_price_usdt"],
        "exit_price_usdt": price,
        "quantity": position["quantity"],
        "entry_total_idr": round(position["entry_total_idr"], 2),
        "exit_proceeds_idr": round(proceeds, 2),
        "pnl_idr": round(pnl, 2),
        "pnl_pct": round(pnl / position["entry_total_idr"] * 100, 3),
        "exit_reason": reason,
        "cost_per_side": COST,
    })
    wallet["trades"] = wallet["trades"][-500:]
    print(f"[SELL PAPER] {position['symbol']} {reason} pnl={pnl:.0f} IDR")

def manage_positions(wallet, rate):
    price_map = prices([position["symbol"] for position in wallet["positions"]])
    keep = []
    closed_symbols = set()

    for position in wallet["positions"]:
        price = price_map.get(position["symbol"])
        if not price:
            keep.append(position)
            continue

        change = price / position["entry_price_usdt"] - 1
        if change <= -SL:
            close_position(wallet, position, price, rate, "STOP_LOSS")
            closed_symbols.add(position["symbol"])
        elif change >= TP:
            close_position(wallet, position, price, rate, "TAKE_PROFIT")
            closed_symbols.add(position["symbol"])
        else:
            position["last_price_usdt"] = price
            position["unrealized_pnl_pct"] = round(change * 100, 3)
            keep.append(position)

    wallet["positions"] = keep
    return price_map, closed_symbols

def scan(rate):
    tickers = universe()
    print(f"[INFO] Scan {len(tickers)} eligible crypto spot pairs")
    results = []

    for index, ticker in enumerate(tickers, 1):
        try:
            result = analyze(ticker, rate)
            if result:
                results.append(result)
        except Exception as error:
            print(
                f"[WARN] {ticker['symbol']}: {type(error).__name__}: {error}",
                file=sys.stderr,
            )
        if index % 10 == 0:
            print(f"[INFO] {index}/{len(tickers)}")
        time.sleep(0.08)

    return sorted(results, key=lambda row: row["score"], reverse=True)[:MAX_SIGNALS], len(tickers)

def open_positions(wallet, signals, rate, price_map, closed_symbols):
    opened = {position["symbol"] for position in wallet["positions"]}

    for signal in signals:
        if len(wallet["positions"]) >= MAX_POS:
            break
        symbol = signal["symbol"]
        if (
            signal["status"] != "SETUP KUAT"
            or symbol in opened
            or symbol in closed_symbols
        ):
            continue

        current_equity = equity(wallet, price_map, rate)
        allocation = min(
            current_equity * MAX_POSITION_EQUITY_PCT,
            float(wallet["cash_idr"]),
        )
        if allocation < 25000:
            break

        market_price = signal["price_usdt"]
        market_price_idr = signal["price_idr"]
        quantity = allocation / (market_price_idr * (1 + COST))
        fill_price = market_price * (1 + COST)
        debit = quantity * market_price_idr * (1 + COST)

        if debit > wallet["cash_idr"] or quantity <= 0:
            continue

        wallet["cash_idr"] -= debit
        wallet["positions"].append({
            "symbol": symbol,
            "quantity": quantity,
            "entry_price_usdt": fill_price,
            "market_entry_price_usdt": market_price,
            "entry_price_idr": fill_price * rate,
            "entry_total_idr": round(debit, 2),
            "allocation_idr": round(debit, 2),
            "stop_loss_usdt": fill_price * (1 - SL),
            "take_profit_usdt": fill_price * (1 + TP),
            "opened_at": now(),
            "signal_score": signal["score"],
            "last_price_usdt": market_price,
        })
        opened.add(symbol)
        # Mark the new position at its observed market price for subsequent sizing.
        price_map[symbol] = market_price
        print(f"[BUY PAPER] {symbol} allocation={debit:.0f} IDR")

def main():
    DATA.mkdir(exist_ok=True)
    rate = fx_rate()
    print(f"[INFO] USD/IDR {rate:.2f}")

    existing = load(WALLET, None)
    # Keep schema v2 wallets: this update must not reset the user's paper capital.
    if not isinstance(existing, dict) or existing.get("schema_version", 0) < 2:
        wallet = default_wallet(rate)
        print(
            f"[RESET] Initialized new paper wallet: "
            f"${INITIAL_CASH_USD:.2f} = Rp{wallet['initial_cash_idr']:,.0f}"
        )
    else:
        wallet = existing
        wallet.setdefault("positions", [])
        wallet.setdefault("trades", [])
        wallet.setdefault("equity_history", [])
        wallet.setdefault("cash_idr", wallet.get("initial_cash_idr", 0))
        print("[INFO] Existing schema v2 wallet retained; initial capital will not be reset.")

    price_map, closed_symbols = manage_positions(wallet, rate)
    signals, universe_count = scan(rate)
    open_positions(wallet, signals, rate, price_map, closed_symbols)

    # Refresh marks after simulated entries and before writing equity.
    price_map.update(prices([position["symbol"] for position in wallet["positions"]]))
    total_equity = equity(wallet, price_map, rate)
    initial = float(wallet["initial_cash_idr"])
    closed_trades = wallet["trades"]
    closed_count = len(closed_trades)
    wins = sum(1 for trade in closed_trades if trade["pnl_idr"] > 0)

    summary = {
        "equity_idr": round(total_equity, 2),
        "cash_idr": round(wallet["cash_idr"], 2),
        "total_pnl_idr": round(total_equity - initial, 2),
        "total_pnl_pct": round((total_equity / initial - 1) * 100, 3) if initial else 0,
        "closed_pnl_idr": round(sum(trade["pnl_idr"] for trade in closed_trades), 2),
        "closed_trades": closed_count,
        "win_rate_pct": round(wins / closed_count * 100, 2) if closed_count else 0,
        "open_positions": len(wallet["positions"]),
        "max_open_positions": MAX_POS,
        "updated_at": now(),
        "usd_idr": round(rate, 2),
        "initial_cash_usd": INITIAL_CASH_USD,
    }

    wallet["equity_history"].append({
        "timestamp": now(),
        "equity_idr": summary["equity_idr"],
        "cash_idr": summary["cash_idr"],
        "total_pnl_idr": summary["total_pnl_idr"],
        "total_pnl_pct": summary["total_pnl_pct"],
    })
    wallet["equity_history"] = wallet["equity_history"][-1000:]
    wallet["schema_version"] = 2
    wallet["updated_at"] = now()
    wallet["last_run"] = summary
    save(WALLET, wallet)

    save(SIGNALS, {
        "generated_at": now(),
        "currency": "IDR",
        "usd_idr": round(rate, 2),
        "assumptions": {
            "initial_cash_usd": INITIAL_CASH_USD,
            "usdt_approx_usd": True,
            "cost_per_side_pct": COST * 100,
            "stop_loss_pct": SL * 100,
            "take_profit_pct": TP * 100,
            "signal_score_is_probability": False,
            "max_open_positions": MAX_POS,
            "max_entry_return_15m_pct": MAX_ENTRY_RET15_PCT,
            "max_entry_return_30m_pct": MAX_ENTRY_RET30_PCT,
            "max_entry_change_24h_pct": MAX_ENTRY_CHANGE24_PCT,
            "max_position_equity_pct": MAX_POSITION_EQUITY_PCT * 100,
            "closed_5m_candles_only": True,
        },
        "universe_pairs_considered": universe_count,
        "signals": signals,
    })
    print("[DONE]", json.dumps(summary, ensure_ascii=False))

if __name__ == "__main__":
    main()
