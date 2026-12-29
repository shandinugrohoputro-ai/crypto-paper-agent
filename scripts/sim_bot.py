#!/usr/bin/env python3
# Crypto Paper Agent V41: predictive pre-mover entry before Top 10 1H / Top 20 24H; paper only.
# Binance public Spot data only. Paper trading; no real orders.

import os
import sys
import time
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

import requests
try:
    from .v17_engine import analyze_timeframes
except ImportError:
    from v17_engine import analyze_timeframes

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
WALLET = DATA / "wallet.json"
SIGNALS = DATA / "signals.json"
LEARNING = DATA / "learning.json"

INITIAL_CASH_USD = float(os.getenv("INITIAL_CASH_USD", "100000"))
MAX_POS = int(os.getenv("MAX_OPEN_POSITIONS", "40"))
FIXED_ENTRY_ALLOCATION_IDR = float(os.getenv("FIXED_ENTRY_ALLOCATION_IDR", "0"))
CASH_RESERVE_IDR = float(os.getenv("CASH_RESERVE_IDR", "100000"))
# V41: predictive pre-mover entry is enabled; reject all buys after target-rank membership.
V41_ENTRY_ENABLED = os.getenv("V41_ENTRY_ENABLED", "true").lower() in ("1", "true", "yes")
V41_MIN_TOP10_1H_PROBABILITY = float(os.getenv("V41_MIN_TOP10_1H_PROBABILITY", "0.12"))
V41_MIN_TOP20_24H_PROBABILITY = float(os.getenv("V41_MIN_TOP20_24H_PROBABILITY", "0.18"))
V41_MIN_FORWARD_SAMPLES = int(os.getenv("V41_MIN_FORWARD_SAMPLES", "40"))
V41_MIN_ENTRY_SCORE = float(os.getenv("V41_MIN_ENTRY_SCORE", "72"))
SL = float(os.getenv("STOP_LOSS_PCT", "1.8")) / 100
TP = float(os.getenv("TAKE_PROFIT_PCT", "12")) / 100
FIXED_TP_ENABLED = os.getenv("FIXED_TP_ENABLED", "false").lower() in ("1", "true", "yes")
SLOT_ALLOCATION_PCT = float(os.getenv("SLOT_ALLOCATION_PCT", "2.5")) / 100
MAX_DEPLOYMENT_PCT = float(os.getenv("MAX_DEPLOYMENT_PCT", "100.0")) / 100
FEE_PER_SIDE = float(os.getenv("FEE_PER_SIDE_PCT", "0.10")) / 100
SLIPPAGE_PER_SIDE = float(os.getenv("SLIPPAGE_PER_SIDE_PCT", "0.05")) / 100
COST = FEE_PER_SIDE + SLIPPAGE_PER_SIDE
MIN_VOL = float(os.getenv("MIN_QUOTE_VOLUME_USDT", "1000000"))
MAX_UNIVERSE = int(os.getenv("MAX_UNIVERSE", "10000"))
MIN_SCORE = int(os.getenv("MIN_SIGNAL_SCORE", "72"))
MAX_SIGNALS = int(os.getenv("MAX_SIGNALS", "30"))
V33_ENTRY_IDR = float(os.getenv("V33_ENTRY_IDR", "10000000000"))
V33_DAILY_ENTRY_LOSS_PCT = float(os.getenv("V33_DAILY_ENTRY_LOSS_PCT", "2.0")) / 100
V33_FIXED_SL_PCT = float(os.getenv("V33_FIXED_SL_PCT", "1.8")) / 100
V33_FIXED_TP_R_MULTIPLE = float(os.getenv("V33_FIXED_TP_R_MULTIPLE", "3.0"))
V33_MAX_PORTFOLIO_RISK_PCT = float(os.getenv("V33_MAX_PORTFOLIO_RISK_PCT", "8.0")) / 100
V34_ENTRY_IDR = float(os.getenv("V34_ENTRY_IDR", "100000000000"))
V34_FIXED_SL_PCT = float(os.getenv("V34_FIXED_SL_PCT", "1.8")) / 100
V34_FIXED_TP_R_MULTIPLE = float(os.getenv("V34_FIXED_TP_R_MULTIPLE", "3.0"))
V34_COIN_MIN_SAMPLES = int(os.getenv("V34_COIN_MIN_SAMPLES", "10"))
V34_COIN_MAX_WIN_RATE = float(os.getenv("V34_COIN_MAX_WIN_RATE", "50.0"))
V34_EXIT_LOSS_THRESHOLD_PCT = float(os.getenv("V34_EXIT_LOSS_THRESHOLD_PCT", "-0.35"))
V35_MIN_COIN_SAMPLES = int(os.getenv("V35_MIN_COIN_SAMPLES", "12"))
V35_MIN_METHOD_SAMPLES = int(os.getenv("V35_MIN_METHOD_SAMPLES", "8"))
V35_WEAK_WR_PCT = float(os.getenv("V35_WEAK_WR_PCT", "50.0"))
V35_WEAK_PF = float(os.getenv("V35_WEAK_PF", "0.80"))
V35_WEAK_EXPECTANCY_PCT = float(os.getenv("V35_WEAK_EXPECTANCY_PCT", "-0.20"))
V35_EXIT_LOSS_PCT = float(os.getenv("V35_EXIT_LOSS_PCT", "-0.60"))
V35_WEAK_MTF_SCORE = float(os.getenv("V35_WEAK_MTF_SCORE", "45"))
V36_BIG_ENTRY_IDR = float(os.getenv("V36_BIG_ENTRY_IDR", "10000000000000"))
V36_LEARNING_ENTRY_IDR = float(os.getenv("V36_LEARNING_ENTRY_IDR", "100000000000"))
V36_MIN_COIN_SAMPLES = int(os.getenv("V36_MIN_COIN_SAMPLES", "30"))
V36_MIN_METHOD_SAMPLES = int(os.getenv("V36_MIN_METHOD_SAMPLES", "15"))
V36_MIN_WIN_RATE_PCT = float(os.getenv("V36_MIN_WIN_RATE_PCT", "60"))
V36_MIN_PROFIT_FACTOR = float(os.getenv("V36_MIN_PROFIT_FACTOR", "1.5"))
V36_MIN_EXPECTANCY_PCT = float(os.getenv("V36_MIN_EXPECTANCY_PCT", "0.25"))
V36_PORTFOLIO_RISK_CAP_PCT = float(os.getenv("V36_PORTFOLIO_RISK_CAP_PCT", "2.0")) / 100
V36_DAILY_LOSS_CAP_PCT = float(os.getenv("V36_DAILY_LOSS_CAP_PCT", "3.0")) / 100
V44_ENTRY_RESET_ID = os.getenv("V44_ENTRY_RESET_ID", "").strip()
V36_OPERATION_ID = os.getenv("V36_OPERATION_ID", "V36_TOPUP_100T_20261229").strip()
V36_CAPITAL_TOPUP_IDR = float(os.getenv("V36_CAPITAL_TOPUP_IDR", "100000000000000"))

# V38 priority mover cohort and microstructure thresholds.
V38_TOP_24H_RANK = int(os.getenv("V38_TOP_24H_RANK", "5"))
V38_TOP_1H_RANK = int(os.getenv("V38_TOP_1H_RANK", "3"))
V38_MICROSTRUCTURE_LIMIT = int(os.getenv("V38_MICROSTRUCTURE_LIMIT", "12"))
V38_MAX_SPREAD_PCT = float(os.getenv("V38_MAX_SPREAD_PCT", "0.35"))
V38_MIN_BOOK_BID_SHARE_PCT = float(os.getenv("V38_MIN_BOOK_BID_SHARE_PCT", "52"))
V38_MIN_TAKER_BUY_PCT = float(os.getenv("V38_MIN_TAKER_BUY_PCT", "52"))
V38_NEWS_FEEDS = ("https://www.coindesk.com/arc/outboundfeeds/rss/", "https://cointelegraph.com/rss")
V38_BULLISH_NEWS_TERMS = ("approval", "approved", "partnership", "launch", "integration", "adoption", "listing", "upgrade", "mainnet", "inflow", "surge", "bullish", "record high")
V38_BEARISH_NEWS_TERMS = ("hack", "exploit", "lawsuit", "investigation", "delist", "delisting", "outage", "breach", "fraud", "bankruptcy", "liquidation", "withdrawals suspended", "bearish")


MAX_ENTRY_RET15_PCT = float(os.getenv("MAX_ENTRY_RET15_PCT", "3.0"))
MAX_ENTRY_RET30_PCT = float(os.getenv("MAX_ENTRY_RET30_PCT", "6.0"))
MAX_ENTRY_CHANGE24_PCT = float(os.getenv("MAX_ENTRY_CHANGE24_PCT", "36.0"))
# V24 early-flow detector: a transparent Binance taker-flow proxy, not wallet identity tracking.
V24_PREMOVER_ENABLED = os.getenv("V24_PREMOVER_ENABLED", "true").lower() in ("1", "true", "yes")
V24_MIN_WHALE_SCORE = int(os.getenv("V24_MIN_WHALE_SCORE", "45"))
V24_MIN_BUY_PRESSURE = float(os.getenv("V24_MIN_BUY_PRESSURE", "54"))
V24_MIN_BUY_PRESSURE_DELTA = float(os.getenv("V24_MIN_BUY_PRESSURE_DELTA", "1.0"))
V24_MIN_QUOTE_ACCELERATION = float(os.getenv("V24_MIN_QUOTE_ACCELERATION", "1.0"))
V24_MIN_RVOL = float(os.getenv("V24_MIN_RVOL", "0.65"))
V24_MAX_RETURN_1H = float(os.getenv("V24_MAX_RETURN_1H", "3.5"))
V24_MAX_CHANGE_24H = float(os.getenv("V24_MAX_CHANGE_24H", "20.0"))
MIN_MOMENTUM_ENTRY_RVOL = float(os.getenv("MIN_MOMENTUM_ENTRY_RVOL", "1.5"))
MIN_REBOUND_ENTRY_RVOL = float(os.getenv("MIN_REBOUND_ENTRY_RVOL", "1.0"))
REENTRY_COOLDOWN_MINUTES = int(os.getenv("REENTRY_COOLDOWN_MINUTES", "60"))
TRAIL_ACTIVATE_PCT = float(os.getenv("TRAIL_ACTIVATE_PCT", "0.8")) / 100
TRAIL_LOCK_PCT = float(os.getenv("TRAIL_LOCK_PCT", "0.2")) / 100
TRAIL_DISTANCE_PCT = float(os.getenv("TRAIL_DISTANCE_PCT", "1.5")) / 100
TRAIL_ATR_MULTIPLIER = float(os.getenv("TRAIL_ATR_MULTIPLIER", "2.2"))
TRAIL_MIN_DISTANCE_PCT = float(os.getenv("TRAIL_MIN_DISTANCE_PCT", "0.8")) / 100
TRAIL_MAX_DISTANCE_PCT = float(os.getenv("TRAIL_MAX_DISTANCE_PCT", "2.5")) / 100
V22_STRUCTURE_EXIT_MIN_PNL_PCT = float(os.getenv("V22_STRUCTURE_EXIT_MIN_PNL_PCT", "-0.65"))
AI_MARKET_GATE_ENABLED = os.getenv("AI_MARKET_GATE_ENABLED", "true").lower() in ("1", "true", "yes")
AI_MARKET_MIN_CONFIDENCE = os.getenv("AI_MARKET_MIN_CONFIDENCE", "MEDIUM").upper()
AI_MARKET_MAX_PROB_15M = float(os.getenv("AI_MARKET_MAX_PROB_15M", "0.42"))
AI_MARKET_MAX_PROB_30M = float(os.getenv("AI_MARKET_MAX_PROB_30M", "0.45"))
MIN_CLOSED_TRADES_FOR_COIN_GATE = int(os.getenv("MIN_CLOSED_TRADES_FOR_COIN_GATE", "15"))
COIN_MIN_PROFIT_FACTOR = float(os.getenv("COIN_MIN_PROFIT_FACTOR", "0.85"))
GLOBAL_EXPECTANCY_LOOKBACK = int(os.getenv("GLOBAL_EXPECTANCY_LOOKBACK", "30"))
GLOBAL_MIN_PROFIT_FACTOR = float(os.getenv("GLOBAL_MIN_PROFIT_FACTOR", "0.85"))
GLOBAL_MIN_EXPECTANCY_PCT = float(os.getenv("GLOBAL_MIN_EXPECTANCY_PCT", "-0.10"))
MOMENTUM_WEAK_TIMEOUT_HOURS = float(os.getenv("MOMENTUM_WEAK_TIMEOUT_HOURS", "0.17"))
WEAK_PROFIT_LOCK_PCT = float(os.getenv("WEAK_PROFIT_LOCK_PCT", "0.15"))
NEGATIVE_HOLD_TIMEOUT_MINUTES = int(os.getenv("NEGATIVE_HOLD_TIMEOUT_MINUTES", "0"))
NEGATIVE_HOLD_MIN_PNL_PCT = float(os.getenv("NEGATIVE_HOLD_MIN_PNL_PCT", "-1.10"))

# Rebound-specific thresholds. These can be changed in GitHub Actions env.
MIN_REBOUND_SCORE = int(os.getenv("MIN_REBOUND_SCORE", "70"))
MIN_STRONG_REBOUND_SCORE = int(os.getenv("MIN_STRONG_REBOUND_SCORE", "78"))
MIN_REBOUND_RVOL = float(os.getenv("MIN_REBOUND_RVOL", "1.15"))
MAX_DISTANCE_FROM_24H_LOW_PCT = float(os.getenv("MAX_DISTANCE_FROM_24H_LOW_PCT", "9.0"))
MAX_24H_DRAWDOWN_PCT = float(os.getenv("MAX_24H_DRAWDOWN_PCT", "18.0"))

# 500 x 5m ~= 41 hours; 720 x 1h ~= 30 days of broader trend context.
KLINES_5M_LIMIT = int(os.getenv("KLINES_5M_LIMIT", "500"))
KLINES_1H_LIMIT = int(os.getenv("KLINES_1H_LIMIT", "720"))

BASES = [
    "https://data-api.binance.vision",
    "https://api1.binance.com",
    "https://api2.binance.com",
    "https://api3.binance.com",
    "https://api.binance.com",
]
S = requests.Session()
S.headers["User-Agent"] = "CryptoPaperAgent/35.0"

EXCLUDED_BASES = {
    # Stablecoins / fiat-linked assets
    "USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "UST", "USTC",
    "EUR", "GBP", "AUD", "BRL", "TRY", "RUB", "UAH", "BIDR", "IDRT",
    "USDE", "USDD", "PYUSD", "EURC", "EURI", "AEUR", "USD1", "RWUSD",
    "USDS", "USDT", "USTB", "USDJ", "USDX", "USDF", "RLUSD", "U",
    # Tokenized commodities / precious metals
    "PAXG", "XAUT", "KAU", "KAG",
    # Known tokenized equities / indices
    "GOOGLB", "MSTRB", "COINB", "TSLAB", "AAPL", "AMZNB", "NVDA",
    "MSFT", "META", "QQQ", "SP500", "SOXSB", "MUB",
    # Additional tokenized equities / leveraged equity products observed in the feed
    "INTC", "BMNR", "SPCX", "SOXL", "XUSD",
}
LEVERAGED_SUFFIXES = ("UP", "DOWN", "BULL", "BEAR")
EXCLUDED_SYMBOLS = {
    "EURUSDT", "PAXGUSDT", "XAUTUSDT", "GOOGLBUSDT", "MSTRBUSDT",
    "COINBUSDT", "TSLABUSDT", "SOXSBUSDT", "RWUSDUSDT", "USD1USDT",
    "MUBUSDT", "RLUSDUSDT", "INTCBUSDT", "BMNRBUSDT", "SPCXBUSDT", "SOXLBUSDT", "XUSDUSDT",
}


def now():
    return datetime.now(ZoneInfo("Asia/Jakarta")).isoformat(timespec="seconds")


def api(path, params=None):
    errors = []
    for base in BASES:
        try:
            response = S.get(base + path, params=params or {}, timeout=20)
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
        "agent_version": "36.0",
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
    if not values:
        return []
    alpha = 2 / (period + 1)
    output = [values[0]]
    for value in values[1:]:
        output.append(alpha * value + (1 - alpha) * output[-1])
    return output


def rsi_series(values, period=14):
    output = [50.0] * len(values)
    if len(values) <= period:
        return output
    gains = []
    losses = []
    for index in range(1, len(values)):
        diff = values[index] - values[index - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
        if index >= period:
            avg_gain = sum(gains[index - period:index]) / period
            avg_loss = sum(losses[index - period:index]) / period
            if avg_loss == 0:
                output[index] = 100.0 if avg_gain else 50.0
            else:
                output[index] = 100 - 100 / (1 + avg_gain / avg_loss)
    return output


def safe_pct(current, previous):
    if not previous:
        return 0.0
    return (current / previous - 1) * 100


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
                    "base_asset": base,
                    "quote_volume": quote_volume,
                    "change24": float(ticker["priceChangePercent"]),
                    "last": last_price,
                })
        except (ValueError, KeyError, TypeError):
            continue

    return sorted(rows, key=lambda row: row["quote_volume"], reverse=True)[:MAX_UNIVERSE]


def get_closed_klines(symbol, interval, limit):
    raw = api("/api/v3/klines", {
        "symbol": symbol,
        "interval": interval,
        "limit": min(limit, 1000),
    })
    # Exclude the currently forming candle; use completed candles only.
    if len(raw) > 1:
        raw = raw[:-1]
    return raw


def analyze(ticker, rate):
    raw5 = get_closed_klines(ticker["symbol"], "5m", KLINES_5M_LIMIT)
    if len(raw5) < 100:
        return None

    high = [float(row[2]) for row in raw5]
    low = [float(row[3]) for row in raw5]
    close = [float(row[4]) for row in raw5]
    volume = [float(row[5]) for row in raw5]
    quote_volume = [float(row[7]) for row in raw5]
    taker_buy_quote = [float(row[10]) for row in raw5]

    price = close[-1]
    e9 = ema(close, 9)
    e21 = ema(close, 21)
    e50 = ema(close, 50)
    rsi_values = rsi_series(close)
    momentum = rsi_values[-1]
    rsi_3bars_ago = rsi_values[-4] if len(rsi_values) >= 4 else momentum
    rsi_rising = momentum > rsi_3bars_ago

    avg_volume20 = sum(volume[-21:-1]) / max(len(volume[-21:-1]), 1)
    rvol = volume[-1] / avg_volume20 if avg_volume20 else 0.0

    # Compare recent taker-buy share with the preceding three completed candles.
    recent_quote = sum(quote_volume[-3:])
    recent_buy = sum(taker_buy_quote[-3:])
    prior_quote = sum(quote_volume[-6:-3])
    prior_buy = sum(taker_buy_quote[-6:-3])
    buy_pressure_recent = recent_buy / recent_quote if recent_quote else 0.5
    buy_pressure_prior = prior_buy / prior_quote if prior_quote else 0.5
    buy_pressure_change = buy_pressure_recent - buy_pressure_prior

    ret15 = price / close[-4] - 1
    ret30 = price / close[-7] - 1
    ret1h = price / close[-13] - 1 if len(close) >= 13 else 0.0
    breakout = price > max(high[-21:-1])

    # Short-term range and location relative to the recent 24h low.
    lookback_24h = min(288, len(close))
    low_24h = min(low[-lookback_24h:])
    high_24h = max(high[-lookback_24h:])
    distance_from_low = safe_pct(price, low_24h)
    range_24h_pct = safe_pct(high_24h, low_24h)
    near_24h_low = distance_from_low <= MAX_DISTANCE_FROM_24H_LOW_PCT

    # Accumulation: price is relatively compressed while quote volume builds.
    range_12 = max(high[-12:]) - min(low[-12:])
    range_12_pct = (range_12 / price * 100) if price else 999
    quote_recent6 = sum(quote_volume[-6:])
    quote_prior6 = sum(quote_volume[-12:-6])
    quote_volume_build = (
        quote_recent6 / quote_prior6 if quote_prior6 > 0 else 1.0
    )
    tight_range = range_12_pct <= 3.5
    volume_build = quote_volume_build >= 1.15

    # Last-candle rejection: long lower wick and close in upper half of candle.
    candle_range = max(high[-1] - low[-1], 1e-12)
    open_price = float(raw5[-1][1])
    lower_wick_pct = (min(close[-1], open_price) - low[-1]) / candle_range
    close_location = (close[-1] - low[-1]) / candle_range
    rejection = lower_wick_pct >= 0.35 and close_location >= 0.55

    # Simple bullish divergence approximation over two adjacent 12-candle windows.
    prior_low = min(low[-24:-12])
    recent_low = min(low[-12:])
    prior_rsi = min(rsi_values[-24:-12])
    recent_rsi_low = min(rsi_values[-12:])
    bullish_divergence = recent_low < prior_low and recent_rsi_low > prior_rsi + 2

    # A seller-pressure fade needs both improving taker-buy share and price stability.
    seller_pressure_fading = (
        buy_pressure_change >= 0.035
        and price >= min(close[-4:])
    )
    reclaim_ema9 = price > e9[-1] and close[-2] <= e9[-2]
    ema9_turning_up = e9[-1] > e9[-4]
    higher_lows = low[-1] > low[-3] and low[-2] >= low[-4]

    # Broader 1h context: approximately one month, used as a regime filter.
    raw1h = get_closed_klines(ticker["symbol"], "1h", KLINES_1H_LIMIT)
    trend_1h = "UNKNOWN"
    change_7d_pct = 0.0
    change_30d_pct = 0.0
    above_1h_ema21 = False
    if len(raw1h) >= 30:
        close1h = [float(row[4]) for row in raw1h]
        ema21_1h = ema(close1h, 21)
        trend_1h = (
            "BULLISH" if close1h[-1] > ema21_1h[-1]
            else "BEARISH"
        )
        above_1h_ema21 = close1h[-1] > ema21_1h[-1]
        change_7d_pct = safe_pct(close1h[-1], close1h[-min(169, len(close1h))])
        change_30d_pct = safe_pct(close1h[-1], close1h[0])

    mtf = analyze_timeframes(raw5, get_closed_klines(ticker["symbol"], "15m", 240), raw1h)
    trend_1h = mtf["metrics"]["trend_1h"]

    # V24: detect accumulation/early demand before a coin becomes a 1h/24h gainer.
    # Binance kline taker-buy quote volume is a flow proxy; it cannot identify wallet owners.
    quote_accel_3 = (
        sum(quote_volume[-3:]) / sum(quote_volume[-6:-3])
        if sum(quote_volume[-6:-3]) > 0 else 0.0
    )
    whale_score, whale_reasons = v24_whale_flow_score(
        buy_pressure_pct=buy_pressure_recent * 100,
        buy_pressure_delta_pct=buy_pressure_change * 100,
        quote_acceleration=quote_accel_3,
        rvol=rvol,
        range_12_pct=range_12_pct,
        close_location=close_location,
        price_above_ema9=price > e9[-1],
        ema9_rising=ema9_turning_up,
    )
    trend15 = mtf["metrics"].get("trend_15m")
    trend5 = mtf["metrics"].get("trend_5m")
    # V27 flow-led accumulation: RVOL supports the setup but is not a hard gate.
    taker_share_pct = buy_pressure_recent * 100
    flow_delta_pct = buy_pressure_change * 100
    v27_flow_trigger = (
        (taker_share_pct >= 54 and (flow_delta_pct >= 1.0 or quote_accel_3 >= 1.25))
        or (taker_share_pct >= 58 and quote_accel_3 >= 1.0)
        or (flow_delta_pct >= 5.0 and quote_accel_3 >= 1.0 and close_location >= 0.60)
    )
    v24_pre_mover = bool(
        V24_PREMOVER_ENABLED and whale_score >= V24_MIN_WHALE_SCORE
        and v27_flow_trigger and quote_accel_3 >= V24_MIN_QUOTE_ACCELERATION
        and rvol >= 0.35 and -0.8 <= ret15 * 100 <= 2.8
        and ret30 * 100 <= 4.5 and ret1h * 100 <= V24_MAX_RETURN_1H
        and ticker["change24"] <= V24_MAX_CHANGE_24H and 30 <= momentum <= 82
        and (close_location >= 0.55 or price > e9[-1] or ema9_turning_up)
        and not (trend15 == "BEARISH" and trend5 == "BEARISH")
        and not (trend_1h == "BEARISH" and trend15 == "BEARISH")
    )

    # Momentum score: rewards established upward movement.
    momentum_checks = [
        (price > e9[-1], 8, "Harga di atas EMA9"),
        (e9[-1] > e21[-1], 12, "EMA9 > EMA21"),
        (e21[-1] > e50[-1], 8, "EMA21 > EMA50"),
        (48 <= momentum <= 70, 10, "RSI momentum sehat"),
        (rvol >= 1.5, 14, "RVOL tinggi"),
        (buy_pressure_recent >= 0.55, 12, "Taker buy dominan"),
        (ret15 > 0.002, 8, "Momentum 15m positif"),
        (ret30 > 0.004, 8, "Momentum 30m positif"),
        (breakout, 12, "Breakout high 20 candle"),
        (ticker["change24"] > -8, 4, "Perubahan 24h tidak terlalu lemah"),
        (above_1h_ema21, 4, "Tren 1h di atas EMA21"),
    ]
    momentum_score = min(
        sum(points for passed, points, _ in momentum_checks if passed), 100
    )

    # Rebound score: detects selling exhaustion, absorption and early recovery.
    rebound_checks = [
        (near_24h_low, 10, "Harga dekat low 24 jam"),
        (32 <= momentum <= 55, 10, "RSI berada di zona pemulihan"),
        (rsi_rising, 10, "RSI mulai naik"),
        (seller_pressure_fading, 15, "Tekanan jual melemah"),
        (buy_pressure_recent >= 0.52, 8, "Taker buy mulai dominan"),
        (rvol >= MIN_REBOUND_RVOL, 10, "Volume di atas rata-rata"),
        (volume_build, 8, "Volume transaksi mulai meningkat"),
        (tight_range, 6, "Harga konsolidasi dalam range sempit"),
        (rejection, 8, "Ada rejection dari harga bawah"),
        (bullish_divergence, 12, "Potensi bullish divergence RSI"),
        (reclaim_ema9 or ema9_turning_up, 8, "Harga mulai pulih terhadap EMA9"),
        (higher_lows, 5, "Struktur higher low mulai terbentuk"),
        (above_1h_ema21 or change_7d_pct > -12, 5, "Konteks 1h tidak terlalu lemah"),
    ]
    rebound_score = min(
        sum(points for passed, points, _ in rebound_checks if passed), 100
    )

    # Do not buy a falling knife: a strong rebound score still needs confirmation.
    rebound_confirmed = (
        rsi_rising
        and (seller_pressure_fading or reclaim_ema9 or higher_lows)
        and rvol >= MIN_REBOUND_ENTRY_RVOL
        and ticker["change24"] > -MAX_24H_DRAWDOWN_PCT
    )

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
        strategy = "OVEREXTENDED"
    elif momentum_score >= MIN_SCORE:
        status = "SETUP KUAT"
        strategy = "MOMENTUM"
    elif rebound_score >= MIN_STRONG_REBOUND_SCORE and rebound_confirmed:
        status = "SETUP REBOUND"
        strategy = "EARLY_REBOUND"
    elif rebound_score >= MIN_REBOUND_SCORE:
        status = "KANDIDAT REBOUND"
        strategy = "ACCUMULATION"
    elif rebound_score >= 50:
        status = "AKUMULASI AWAL"
        strategy = "ACCUMULATION"
    else:
        status = "WATCH"
        strategy = "NONE"

    reasons = [
        message for passed, _, message in momentum_checks if passed
    ]
    reasons += [
        message for passed, _, message in rebound_checks if passed
    ]
    reasons += overextended_reasons

    return {
        "symbol": ticker["symbol"],
        "base_asset": ticker.get("base_asset", ticker["symbol"][:-4] if ticker["symbol"].endswith("USDT") else ticker["symbol"]),
        "score": max(momentum_score, rebound_score),
        "momentum_score": momentum_score,
        "rebound_score": rebound_score,
        "strategy": strategy,
        "status": status,
        "price_usdt": price,
        "price_idr": price * rate,
        "change_24h_pct": ticker["change24"],
        "return_1h_pct": round(ret1h * 100, 3),
        "v24_whale_flow_score": whale_score,
        "v24_whale_flow_proxy": True,
        "v24_whale_flow_reasons": whale_reasons,
        "v24_quote_volume_acceleration_15m": round(quote_accel_3, 3),
        "v24_pre_mover_candidate": v24_pre_mover,
        "v26_accumulation_quality_score": round(min(100, max(0,
            (buy_pressure_recent * 100 - 48) * 1.15
            + max(-2, min(12, buy_pressure_change * 100 + 2)) * 1.45
            + max(0, min(3.0, quote_accel_3 - 0.7)) * 7.0
            + max(0, min(2.5, rvol - 0.7)) * 6.0
            + max(0, 3.5 - range_12_pct) * 2.2
            + close_location * 8.0
            + (5 if ema9_turning_up else 0)
        )), 1),
        "v26_flow_pressure_delta_pct": round(buy_pressure_change * 100, 2),
        "v26_quote_acceleration_3x5m": round(quote_accel_3, 3),
        "v26_compression_range_pct": round(range_12_pct, 3),
        "change_7d_pct": round(change_7d_pct, 3),
        "change_30d_pct": round(change_30d_pct, 3),
        "trend_1h": trend_1h,
        "rsi_5m": round(momentum, 2),
        "rsi_rising": rsi_rising,
        "rvol": round(rvol, 2),
        "buy_pressure_pct": round(buy_pressure_recent * 100, 1),
        "buy_pressure_change_pct": round(buy_pressure_change * 100, 2),
        "distance_from_24h_low_pct": round(distance_from_low, 3),
        "distance_from_24h_high_pct": round(safe_pct(price, high_24h), 3),
        "quote_volume_24h_usdt": round(float(ticker.get("quote_volume", 0) or 0), 2),
        "reclaim_ema9": bool(reclaim_ema9),
        "higher_lows": bool(higher_lows),
        "range_12_candles_pct": round(range_12_pct, 3),
        "quote_volume_build_ratio": round(quote_volume_build, 2),
        "return_15m_pct": round(ret15 * 100, 3),
        "return_30m_pct": round(ret30 * 100, 3),
        "rebound_confirmed": rebound_confirmed,
        "reasons": list(dict.fromkeys(reasons)),
        **mtf["metrics"],
        "chart": mtf["chart"],
        "analyzed_at": now(),
    }




def v38_is_priority_mover(signal):
    """Legacy V38 cohort retained for analytics only; never used as a V41 BUY trigger."""
    try:
        rank_1h = int((signal or {}).get("mover_1h_rank") or 999)
        rank_24h = int((signal or {}).get("mover_24h_rank") or 999)
    except (TypeError, ValueError):
        return False
    return 1 <= rank_1h <= V38_TOP_1H_RANK or 1 <= rank_24h <= V38_TOP_24H_RANK


def v38_orderbook_is_confirmed(spread_pct, bid_share_pct, taker_buy_pct):
    """Require a tight spread plus bid depth and aggressive-buy confirmation."""
    try:
        return bool(
            float(spread_pct) <= V38_MAX_SPREAD_PCT
            and float(bid_share_pct) >= V38_MIN_BOOK_BID_SHARE_PCT
            and float(taker_buy_pct) >= V38_MIN_TAKER_BUY_PCT
        )
    except (TypeError, ValueError):
        return False


def fetch_v38_news():
    """Fetch public RSS headlines once per scan; missing feeds never crash the trading scan."""
    headlines, feed_status = [], []
    for url in V38_NEWS_FEEDS:
        try:
            response = S.get(url, timeout=8)
            response.raise_for_status()
            root = ET.fromstring(response.content)
            items = root.findall(".//item")
            if not items:
                items = [node for node in root.iter() if node.tag.lower().endswith("entry")]
            count = 0
            for item in items[:35]:
                def child_text(name):
                    node = next((n for n in list(item) if n.tag.lower().endswith(name.lower())), None)
                    return (node.text or "").strip() if node is not None else ""
                title = child_text("title")
                description = re.sub(r"<[^>]+>", " ", child_text("description") or child_text("summary"))
                link = child_text("link")
                if title:
                    headlines.append({
                        "title": re.sub(r"\s+", " ", title)[:240],
                        "description": re.sub(r"\s+", " ", description)[:500],
                        "url": link[:500],
                        "source": url,
                    })
                    count += 1
            feed_status.append({"source": url, "status": "OK", "items": count})
        except Exception as error:
            feed_status.append({"source": url, "status": "UNAVAILABLE", "error": str(error)[:180]})
    return headlines[:70], feed_status


def apply_v38_market_intelligence(signals):
    """Add live order-book + aggTrade checks and matched news context for V41 pre-mover candidates."""
    by_symbol = {row.get("symbol"): row for row in signals}
    top24 = sorted(signals, key=lambda x: float(x.get("change_24h_pct", -999)), reverse=True)
    top1 = sorted(signals, key=lambda x: float(x.get("return_1h_pct", -999)), reverse=True)
    # Prioritize early-flow/radar candidates for order-book checks; current leaders are not V41 entry targets.
    radar = sorted(
        [x for x in signals if x.get("v24_pre_mover_candidate") or float(x.get("v26_accumulation_quality_score", 0) or 0) >= 35],
        key=lambda x: (float(x.get("v24_whale_flow_score", 0) or 0), float(x.get("v26_accumulation_quality_score", 0) or 0), float(x.get("rvol", 0) or 0)),
        reverse=True,
    )
    shortlist, seen = [], set()
    pool = radar[:V38_MICROSTRUCTURE_LIMIT] + top24[:V38_TOP_24H_RANK] + top1[:V38_TOP_1H_RANK]
    for row in pool:
        symbol = row.get("symbol")
        if symbol and symbol not in seen and len(shortlist) < V38_MICROSTRUCTURE_LIMIT:
            shortlist.append(symbol)
            seen.add(symbol)
    for row in signals:
        row.setdefault("v38_orderbook_checked", False)
        row.setdefault("v38_orderbook_confirmed", False)
        row.setdefault("v38_news_match_count", 0)
        row.setdefault("v38_news_sentiment_score", 0)
        row.setdefault("v38_news_headlines", [])
    for symbol in shortlist:
        row = by_symbol.get(symbol)
        if not row:
            continue
        try:
            book = api("/api/v3/depth", {"symbol": symbol, "limit": 20})
            bids, asks = book.get("bids", []), book.get("asks", [])
            bid_notional = sum(float(price) * float(qty) for price, qty in bids)
            ask_notional = sum(float(price) * float(qty) for price, qty in asks)
            total_depth = bid_notional + ask_notional
            bid_share = bid_notional / total_depth * 100 if total_depth else 0.0
            best_bid = float(bids[0][0]) if bids else 0.0
            best_ask = float(asks[0][0]) if asks else 0.0
            mid = (best_bid + best_ask) / 2 if best_bid and best_ask else 0.0
            spread = (best_ask - best_bid) / mid * 100 if mid else 999.0
            trades = api("/api/v3/aggTrades", {"symbol": symbol, "limit": 100})
            total_quote = buy_quote = 0.0
            for trade in trades:
                quote = float(trade.get("p", 0)) * float(trade.get("q", 0))
                total_quote += quote
                if not bool(trade.get("m", True)):
                    buy_quote += quote
            taker_buy = buy_quote / total_quote * 100 if total_quote else 0.0
            row.update({
                "v38_orderbook_checked": True,
                "v38_orderbook_bid_share_pct": round(bid_share, 2),
                "v38_orderbook_taker_buy_pct": round(taker_buy, 2),
                "v38_orderbook_spread_pct": round(spread, 4),
                "v38_orderbook_depth_usdt": round(total_depth, 2),
                "v38_orderbook_confirmed": v38_orderbook_is_confirmed(spread, bid_share, taker_buy),
            })
        except Exception as error:
            row["v38_orderbook_error"] = str(error)[:180]
            print(f"[V38 ORDER FLOW] {symbol}: {error}", file=sys.stderr)

    headlines, feed_status = fetch_v38_news()
    for row in signals:
        base = str(row.get("base_asset") or (
            row.get("symbol", "")[:-4] if row.get("symbol", "").endswith("USDT") else row.get("symbol", "")
        )).upper()
        if len(base) < 3:
            continue
        pattern = re.compile(r"(?<![A-Z0-9])\$?" + re.escape(base) + r"(?![A-Z0-9])", re.I)
        matched = [item for item in headlines if pattern.search(item["title"] + " " + item["description"])]
        score = 0
        for item in matched:
            content = (item["title"] + " " + item["description"]).lower()
            score += sum(1 for term in V38_BULLISH_NEWS_TERMS if term in content)
            score -= sum(1 for term in V38_BEARISH_NEWS_TERMS if term in content)
        row["v38_news_match_count"] = len(matched)
        row["v38_news_sentiment_score"] = max(-5, min(5, score))
        row["v38_news_headlines"] = [{"title": x["title"], "url": x["url"]} for x in matched[:3]]
    return {
        "fetched_at": now(), "feed_status": feed_status,
        "headline_count": len(headlines),
        "matched_symbol_count": sum(1 for row in signals if row.get("v38_news_match_count")),
        "sources": list(V38_NEWS_FEEDS),
        "method": "public RSS headlines with transparent ticker/keyword matching; not an LLM sentiment model",
    }


def build_v38_ai_market_brief(signals, wallet, market_news):
    """Generate an auditable paper-trading brief from mover ranks, MTF, news and order flow."""
    top24 = sorted(signals, key=lambda x: float(x.get("change_24h_pct", -999)), reverse=True)[:V38_TOP_24H_RANK]
    top1 = sorted(signals, key=lambda x: float(x.get("return_1h_pct", -999)), reverse=True)[:V38_TOP_1H_RANK]
    radar = sorted(
        [x for x in signals if float(x.get("v26_accumulation_quality_score", 0)) >= 35],
        key=lambda x: (
            max(float(x.get("ai_future_top3_1h_probability") or -1), float(x.get("ai_future_top5_24h_probability") or -1)),
            float(x.get("v26_accumulation_quality_score", 0)),
            float(x.get("v24_whale_flow_score", 0)),
        ),
        reverse=True,
    )[:10]
    priority, seen = [], set()
    for row in top1 + top24:
        symbol = row.get("symbol")
        if symbol and symbol not in seen:
            priority.append(row)
            seen.add(symbol)
    active = {p.get("symbol") for p in wallet.get("positions", [])}
    # Never let legacy huge-capital results block or inflate the fresh V42 Rp1m cohort.
    cohort_wallet = dict(wallet)
    cohort_wallet["trades"] = [t for t in wallet.get("trades", []) if t.get("capital_cohort") == "TAKESHI_V42"]
    stats_by_symbol = learning_report(cohort_wallet).get("symbol_performance", {})
    recommendations = []
    for row in priority:
        symbol = row.get("symbol")
        rank1, rank24 = row.get("mover_1h_rank"), row.get("mover_24h_rank")
        reasons = []
        technical_ok = v26_technical_entry_ok(row)
        premover_ok = v24_pre_mover_entry_ok(row)
        if symbol in active:
            decision = "HOLD · POSISI AKTIF"
        elif not premover_ok:
            decision = "WAIT · PRE-MOVER / WHALE FLOW BELUM LOLOS"
            reasons = v24_pre_mover_entry_reasons(row)
        elif not v41_orderflow_entry_ok(row):
            decision = "WAIT · ORDER FLOW BELUM KONFIRMASI"
            reasons = ["Order book belum konfirmasi dan spread/tekanan beli alternatif V41 belum memenuhi syarat."]
        elif int(row.get("v38_news_sentiment_score", 0)) <= -2:
            decision = "AVOID · RISIKO BERITA"
            reasons = ["Headline yang cocok dengan ticker menunjukkan kata kunci risiko negatif."]
        elif row.get("market_risk_off") and not row.get("v31_risk_off_recovery_eligible"):
            decision = "WAIT · BTC RISK-OFF"
            reasons = ["Pasar luas sedang risk-off; tunggu pemulihan yang terkonfirmasi."]
        else:
            path = "DUAL_CONFIRMATION" if technical_ok else "PREMOVER_WHALE_FLOW"
            coin = stats_by_symbol.get(symbol, {})
            method = (coin.get("strategy_performance", {}) or {}).get(path, {})
            tier = v36_entry_assessment(coin, method)
            if tier["tier"] == "BLOCKED":
                decision = "AVOID · RIWAYAT KINERJA"
                reasons = [tier["reason"]]
            elif wallet.get("v33_daily_stop_triggered"):
                decision = "WAIT · DAILY RISK STOP"
                reasons = ["Batas risiko harian menghentikan entry baru."]
            else:
                decision = "BUY READY · PAPER"
                reasons = ["PRE-MOVER + WHALE FLOW meningkat sebelum target rank; teknikal hanya konfirmasi tambahan bila lolos."]
        price = float(row.get("price_usdt", 0) or 0)
        recommendations.append({
            "symbol": symbol, "decision": decision, "reason": " ".join(str(x) for x in reasons[:3]),
            "rank_1h": rank1, "rank_24h": rank24,
            "return_1h_pct": row.get("return_1h_pct"), "change_24h_pct": row.get("change_24h_pct"),
            "price_usdt": price,
            "stop_loss_usdt": round(price * (1 - V34_FIXED_SL_PCT), 12) if price else None,
            "take_profit_usdt": round(price * (1 + V34_FIXED_SL_PCT * V34_FIXED_TP_R_MULTIPLE), 12) if price else None,
            "orderbook_confirmed": bool(row.get("v38_orderbook_confirmed")),
            "bid_share_pct": row.get("v38_orderbook_bid_share_pct"),
            "taker_buy_pct": row.get("v38_orderbook_taker_buy_pct"),
            "spread_pct": row.get("v38_orderbook_spread_pct"),
            "news_match_count": row.get("v38_news_match_count", 0),
            "news_sentiment_score": row.get("v38_news_sentiment_score", 0),
            "ai_top1h_probability": row.get("ai_gain1h_probability_15m"),
            "ai_top24h_probability": row.get("ai_gain24h_probability_15m"),
        })
    top24_text = ", ".join(
        f"{x.get('symbol')} ({float(x.get('change_24h_pct', 0)):+.2f}%)" for x in top24
    ) or "belum tersedia"
    top1_text = ", ".join(
        f"{x.get('symbol')} ({float(x.get('return_1h_pct', 0)):+.2f}%)" for x in top1
    ) or "belum tersedia"
    radar_text = ", ".join(
        f"{x.get('symbol')} (Top3-1H {float(x.get('ai_future_top3_1h_probability') or 0) * 100:.0f}%, Top5-24H {float(x.get('ai_future_top5_24h_probability') or 0) * 100:.0f}%)"
        for x in radar[:3]
    ) or "belum ada kandidat kuat"
    buy_ready = [x["symbol"] for x in recommendations if x["decision"] == "BUY READY · PAPER"]
    waiting = [x["symbol"] for x in recommendations if x["decision"].startswith("WAIT")]
    market_regime = "RISK-OFF" if any(x.get("market_risk_off") for x in signals) else "NORMAL / CAMPURAN"
    summary = (
        f"Regime {market_regime}. Top 3 mover 1H: {top1_text}. Top 5 mover 24H: {top24_text}. "
        f"Kandidat pre-mover: {radar_text}. "
        + (f"Instruksi AI: BUY READY PAPER untuk {', '.join(buy_ready)}."
           if buy_ready else "Instruksi AI: belum ada BUY yang lolos seluruh konfirmasi; jangan memaksa entry.")
        + (f" Menunggu konfirmasi: {', '.join(waiting)}." if waiting else "")
    )
    news_items = []
    for row in priority:
        for item in row.get("v38_news_headlines", []):
            if item not in news_items:
                news_items.append(item)
    return {
        "version": "V41", "generated_at": now(),
        "engine": "rule-based market analyst + per-coin forward-learning model",
        "summary": summary, "market_regime": market_regime,
        "top5_24h": [{"symbol": x.get("symbol"), "change_24h_pct": x.get("change_24h_pct")} for x in top24],
        "top3_1h": [{"symbol": x.get("symbol"), "return_1h_pct": x.get("return_1h_pct")} for x in top1],
        "premover_watch": [{
            "symbol": x.get("symbol"),
            "ai_top3_1h_probability": x.get("ai_future_top3_1h_probability"),
            "ai_top5_24h_probability": x.get("ai_future_top5_24h_probability"),
            "top3_1h_samples": x.get("ai_future_top3_1h_samples", 0),
            "top5_24h_samples": x.get("ai_future_top5_24h_samples", 0),
            "score": x.get("v26_accumulation_quality_score"),
            "flow_score": x.get("v24_whale_flow_score"),
        } for x in radar],
        "recommendations": recommendations, "news_headlines": news_items[:8],
        "news_status": market_news,
        "disclaimer": "BUY READY adalah instruksi paper-trading, bukan order sungguhan. Berita memakai pencocokan ticker/kata kunci RSS, bukan pemahaman LLM; order book adalah snapshot dan dapat berubah.",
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
    market_value = 0.0
    for position in wallet["positions"]:
        mark_price = price_map.get(
            position["symbol"],
            position.get("last_price_usdt", position["entry_price_usdt"]),
        )
        market_value += position["quantity"] * mark_price * rate * (1 - COST)
    return float(wallet["cash_idr"]) + market_value


def takeshi_journal_add(wallet, event):
    rows = wallet.setdefault('takeshi_journal', [])
    rows.append(event)
    wallet['takeshi_journal'] = rows[-100:]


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
        "strategy": position.get("strategy", "UNKNOWN"),
        "entry_path": position.get("entry_path", "TECHNICAL"),
        "signal_score": position.get("signal_score"),
        "entry_features": position.get("entry_features"),
        "v36_trade": bool(position.get("v36_trade", False)),
        "v36_entry_tier": position.get("v36_entry_tier"),
        "v36_entry_mover_1h_rank": position.get("v36_entry_mover_1h_rank"),
        "v36_entry_top10_1h_appearances": position.get("v36_entry_top10_1h_appearances"),
        "v36_entry_coin_win_rate_pct": position.get("v36_entry_coin_win_rate_pct"),
        "v36_entry_coin_samples": position.get("v36_entry_coin_samples"),
        "v36_entry_coin_profit_factor": position.get("v36_entry_coin_profit_factor"),
        "v36_entry_coin_expectancy_pct": position.get("v36_entry_coin_expectancy_pct"),
        "v36_entry_method_win_rate_pct": position.get("v36_entry_method_win_rate_pct"),
        "v36_entry_method_samples": position.get("v36_entry_method_samples"),
        "cost_per_side": COST,
        "capital_cohort": position.get("capital_cohort", wallet.get("active_capital_cohort", "LEGACY_UNCLASSIFIED")),
    })
    if position.get("v33_trade"):
        wallet["trades"][-1]["v33_trade"] = True
    wallet["trades"] = wallet["trades"][-2000:]
    trade = wallet["trades"][-1]
    if trade.get("capital_cohort") == "TAKESHI_V42":
        outcome = "untung" if pnl > 0 else "rugi"
        tone = "Selamat" if pnl > 0 else "Maaf"
        review = (f"{tone}, posisi {position['symbol']} ditutup {outcome}: PnL net Rp{pnl:,.0f} "
                  f"({trade['pnl_pct']:.3f}%). Alasan keluar: {reason}. "
                  f"Entry score {position.get('signal_score', 'n/a')}; whale-flow "
                  f"{position.get('v24_whale_flow_score', 'n/a')}; jalur {position.get('entry_path', 'n/a')}. "
                  "Hasil ini akan masuk evaluasi performa Takeshi.")
        trade["takeshi_review"] = review
        takeshi_journal_add(wallet, {"type":"EXIT","timestamp":now(),"symbol":position["symbol"],
            "outcome":outcome.upper(),"pnl_idr":round(pnl,2),"pnl_pct":trade["pnl_pct"],
            "reason":reason,"message":review,"capital_cohort":"TAKESHI_V42"})
    print(f"[SELL PAPER] {position['symbol']} {reason} pnl={pnl:.0f} IDR")


def atr_trailing_distance(candles, peak):
    """V22: 2.2x ATR(14) on completed 1m candles, clamped to 0.8%-2.5%."""
    if not candles or peak <= 0:
        return peak * TRAIL_DISTANCE_PCT
    sample = candles[-15:]
    true_ranges = []
    previous_close = float(sample[0][4])
    for row in sample[1:]:
        high, low, close = float(row[2]), float(row[3]), float(row[4])
        true_ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
        previous_close = close
    atr = sum(true_ranges) / len(true_ranges) if true_ranges else peak * TRAIL_DISTANCE_PCT
    raw = atr * TRAIL_ATR_MULTIPLIER
    return min(max(raw, peak * TRAIL_MIN_DISTANCE_PCT), peak * TRAIL_MAX_DISTANCE_PCT)


def recent_exit_trigger(position, current_price):
    """Evaluate completed 1m candles in order; SL wins if both barriers hit in one candle."""
    symbol = position["symbol"]
    entry = float(position["entry_price_usdt"])
    # Tighten legacy V17 stops to the V18 hard-risk ceiling; never loosen a stop.
    base_stop = max(float(position.get("stop_loss_usdt") or entry * (1 - SL)), entry * (1 - SL))
    target = float(position.get("take_profit_usdt") or entry * (1 + TP))
    peak = max(float(position.get("peak_price_usdt", entry)), entry)
    last_stop = max(base_stop, float(position.get("active_stop_loss_usdt", base_stop)))
    observed_low = current_price
    observed_high = current_price
    try:
        opened = datetime.fromisoformat(position["opened_at"].replace("Z", "+00:00"))
        opened_ms = int(opened.timestamp() * 1000)
        first_full_minute = ((opened_ms // 60000) + 1) * 60000
        last_check = position.get("last_risk_check_at")
        since = datetime.fromisoformat(last_check.replace("Z", "+00:00")) if last_check else opened
        since_ms = int(since.timestamp() * 1000)
        checkpoint_minute = (since_ms // 60000) * 60000
        start_ms = max(first_full_minute, checkpoint_minute)
        candles = api("/api/v3/klines", {
            "symbol": symbol, "interval": "1m", "startTime": start_ms, "limit": 1000
        })
        completed = candles[:-1] if candles else []
        relevant = [row for row in completed if int(row[0]) >= start_ms]
        position["last_risk_check_at"] = now()
        for candle_index, row in enumerate(relevant):
            candle_high = float(row[2])
            candle_low = float(row[3])
            candle_close = float(row[4])
            observed_low = min(observed_low, candle_low)
            observed_high = max(observed_high, candle_high)

            # Apply the stop known before this candle. OHLC cannot reveal intrabar order.
            peak_return = peak / entry - 1 if entry else 0.0
            stop = max(base_stop, last_stop)
            trailing_active = peak_return >= TRAIL_ACTIVATE_PCT
            if trailing_active:
                trail_distance = atr_trailing_distance(relevant[:candle_index], peak)
                stop = max(stop, entry * (1 + TRAIL_LOCK_PCT), peak - trail_distance)
            if candle_low <= stop:
                position["peak_price_usdt"] = peak
                position["active_stop_loss_usdt"] = stop
                position["trailing_active"] = trailing_active
                reason = "TRAILING_STOP" if trailing_active and stop > base_stop else "STOP_LOSS"
                return reason, stop, {"low_1m": observed_low, "high_1m": observed_high, "active_stop": stop}
            if FIXED_TP_ENABLED and candle_high >= target:
                position["peak_price_usdt"] = peak
                position["active_stop_loss_usdt"] = stop
                position["trailing_active"] = trailing_active
                return "TAKE_PROFIT", target, {"low_1m": observed_low, "high_1m": observed_high, "active_stop": stop}

            # A candle's high only raises the trailing stop for subsequent candles.
            peak = max(peak, candle_high, candle_close)
            last_stop = max(last_stop, stop)
    except Exception as exc:
        print(f"[WARN] 1m risk candles {symbol}: {exc}; fallback to ticker price", file=sys.stderr)

    peak_return = peak / entry - 1 if entry else 0.0
    trailing_active = peak_return >= TRAIL_ACTIVATE_PCT
    stop = max(base_stop, last_stop)
    if trailing_active:
        stop = max(stop, entry * (1 + TRAIL_LOCK_PCT), peak * (1 - TRAIL_DISTANCE_PCT))
    observed_low = min(observed_low, current_price)
    observed_high = max(observed_high, current_price)
    if current_price <= stop:
        position["peak_price_usdt"] = peak
        position["active_stop_loss_usdt"] = stop
        position["trailing_active"] = trailing_active
        reason = "TRAILING_STOP" if trailing_active and stop > base_stop else "STOP_LOSS"
        return reason, current_price if current_price < stop else stop, {"low_1m": observed_low, "high_1m": observed_high, "active_stop": stop}
    if FIXED_TP_ENABLED and current_price >= target:
        position["peak_price_usdt"] = peak
        position["active_stop_loss_usdt"] = stop
        position["trailing_active"] = trailing_active
        return "TAKE_PROFIT", target, {"low_1m": observed_low, "high_1m": observed_high, "active_stop": stop}

    peak = max(peak, current_price)
    peak_return = peak / entry - 1 if entry else 0.0
    trailing_active = peak_return >= TRAIL_ACTIVATE_PCT
    if trailing_active:
        stop = max(base_stop, entry * (1 + TRAIL_LOCK_PCT), peak * (1 - TRAIL_DISTANCE_PCT))
    position["peak_price_usdt"] = peak
    position["active_stop_loss_usdt"] = stop
    position["stop_loss_usdt"] = max(float(position.get("stop_loss_usdt") or base_stop), base_stop)
    position["trailing_active"] = trailing_active
    return None, current_price, {"low_1m": observed_low, "high_1m": observed_high, "active_stop": stop}


def wilson_lower_bound_pct(wins, samples, z=1.96):
    """95% Wilson lower confidence bound for a historical win rate."""
    n = max(0, int(samples))
    w = max(0, min(n, int(wins)))
    if n == 0:
        return None
    p = w / n
    z2 = z * z
    denominator = 1 + z2 / n
    centre = p + z2 / (2 * n)
    margin = z * ((p * (1 - p) / n + z2 / (4 * n * n)) ** 0.5)
    return round(max(0.0, (centre - margin) / denominator) * 100, 2)


def v34_position_risk_assessment(coin_stats, method_stats, signal, pnl_pct):
    """V35 Takeshi: confidence-aware evidence; WR alone can never force an exit."""
    coin_stats = coin_stats or {}
    method_stats = method_stats or {}
    samples = int(coin_stats.get("closed_trades", 0) or 0)
    wins = int(coin_stats.get("wins", round(samples * float(coin_stats.get("win_rate_pct", 0) or 0) / 100)) or 0)
    wr = float(coin_stats.get("win_rate_pct", 0.0) or 0.0)
    pf_raw = coin_stats.get("profit_factor")
    pf = float("inf") if pf_raw == "inf" else (float(pf_raw) if pf_raw is not None else None)
    expectancy = float(coin_stats.get("expectancy_pct", coin_stats.get("avg_pnl_pct", 0.0)) or 0.0)
    method_samples = int(method_stats.get("closed_trades", 0) or 0)
    method_wr = float(method_stats.get("win_rate_pct", 0.0) or 0.0)
    method_pf_raw = method_stats.get("profit_factor")
    method_pf = float("inf") if method_pf_raw == "inf" else (float(method_pf_raw) if method_pf_raw is not None else None)
    method_expectancy = float(method_stats.get("expectancy_pct", method_stats.get("avg_pnl_pct", 0.0)) or 0.0)
    lower = wilson_lower_bound_pct(wins, samples)
    confidence = "HIGH" if samples >= 30 else ("MEDIUM" if samples >= 12 else "LOW")
    enough = samples >= V35_MIN_COIN_SAMPLES
    coin_weak = bool(
        enough and wr < V35_WEAK_WR_PCT
        and pf is not None and pf < V35_WEAK_PF
        and expectancy <= V35_WEAK_EXPECTANCY_PCT
    )
    method_weak = bool(
        method_samples >= V35_MIN_METHOD_SAMPLES
        and method_pf is not None and method_pf < V35_WEAK_PF
        and method_expectancy < 0
    )
    trend5 = str((signal or {}).get("trend_5m", "")).upper()
    trend15 = str((signal or {}).get("trend_15m", "")).upper()
    score = float((signal or {}).get("v17_score", (signal or {}).get("score", 100)) or 0)
    momentum_weak = (trend5 == "BEARISH" and trend15 == "BEARISH") or score < V35_WEAK_MTF_SCORE
    exit_now = bool(coin_weak and momentum_weak and float(pnl_pct) <= V35_EXIT_LOSS_PCT)
    if exit_now:
        status, reason = "EXIT", "Sampel memadai + PF/expectancy koin lemah + momentum live rusak + posisi melewati ambang rugi"
    elif coin_weak or method_weak:
        status, reason = "WASPADA", "Statistik net koin/metode melemah; tunggu konfirmasi momentum, WR bukan pemicu jual tunggal"
    elif samples < V35_MIN_COIN_SAMPLES:
        status, reason = "DATA TERBATAS", "Sampel trade belum cukup; confidence statistik rendah"
    else:
        status, reason = "HOLD", "Statistik koin belum menunjukkan kombinasi risiko EXIT; hard SL/TP tetap prioritas"
    if status == "DATA TERBATAS":
        status = "RIWAYAT AWAL"
        reason = f"Baru {samples} trade selesai; butuh minimal {V36_MIN_COIN_SAMPLES} untuk menilai performa koin. Posisi pembelajaran dibatasi Rp{V36_LEARNING_ENTRY_IDR:,.0f}."
    return {
        "status": status, "reason": reason, "exit": exit_now,
        "coin_win_rate_pct": wr if samples else None, "coin_samples": samples,
        "coin_wr_lower_95_pct": lower, "confidence": confidence,
        "method_win_rate_pct": method_wr if method_samples else None,
        "method_samples": method_samples, "profit_factor": pf_raw,
        "expectancy_pct": expectancy,
        "method_profit_factor": method_pf_raw,
        "method_expectancy_pct": method_expectancy if method_samples else None,
        "momentum_weak": momentum_weak,
    }

def apply_v34_position_intelligence(wallet, signals, price_map, rate):
    signal_map = {s.get("symbol"): s for s in signals}
    stats = learning_report(wallet).get("symbol_performance", {})
    keep, closed = [], set()
    for p in wallet.get("positions", []):
        coin = stats.get(p.get("symbol"), {})
        path = p.get("entry_path", "TECHNICAL")
        method = (coin.get("strategy_performance", {}) or {}).get(path, {})
        signal = signal_map.get(p.get("symbol"))
        price = price_map.get(p.get("symbol"), p.get("last_price_usdt", p.get("entry_price_usdt", 0)))
        entry = float(p.get("entry_price_usdt", 0) or 0)
        pnl_pct = ((float(price) / entry - 1) * 100) if entry else 0.0
        assessment = v34_position_risk_assessment(coin, method, signal, pnl_pct)
        p["v35_risk_status"] = assessment["status"]
        p["v35_risk_reason"] = assessment["reason"]
        p["v35_coin_win_rate_pct"] = assessment["coin_win_rate_pct"]
        p["v35_coin_closed_trades"] = assessment["coin_samples"]
        p["v35_coin_wr_lower_95_pct"] = assessment["coin_wr_lower_95_pct"]
        p["v35_wr_confidence"] = assessment["confidence"]
        p["v35_method_win_rate_pct"] = assessment["method_win_rate_pct"]
        p["v35_method_closed_trades"] = assessment["method_samples"]
        p["v35_profit_factor"] = assessment["profit_factor"]
        p["v35_expectancy_pct"] = assessment["expectancy_pct"]
        p["v35_method_profit_factor"] = assessment["method_profit_factor"]
        p["v35_method_expectancy_pct"] = assessment["method_expectancy_pct"]
        p["v35_momentum_weak"] = assessment["momentum_weak"]
        if assessment["exit"] and price:
            close_position(wallet, p, float(price), rate, "V35_TAKESHI_CONFIDENCE_RISK_EXIT")
            closed.add(p["symbol"])
        else:
            keep.append(p)
    wallet["positions"] = keep
    return closed


def manage_positions(wallet, rate):
    price_map = prices([position["symbol"] for position in wallet["positions"]])
    keep = []
    closed_symbols = set()

    for position in wallet["positions"]:
        price = price_map.get(position["symbol"])
        if not price:
            keep.append(position)
            continue

        reason, exit_price, observed = recent_exit_trigger(position, price)
        position["last_risk_low_1m"] = observed["low_1m"]
        position["last_risk_high_1m"] = observed["high_1m"]
        position["active_stop_loss_usdt"] = observed.get("active_stop", position.get("stop_loss_usdt"))
        if reason:
            close_position(wallet, position, exit_price, rate, reason)
            closed_symbols.add(position["symbol"])
            continue

        position["last_price_usdt"] = price
        position["unrealized_pnl_pct"] = round(
            (price / position["entry_price_usdt"] - 1) * 100, 3
        )
        keep.append(position)

    wallet["positions"] = keep
    return price_map, closed_symbols


def trade_performance_metrics(rows):
    """Net paper-trade metrics. pnl_pct includes simulated entry and exit costs."""
    wins = [t for t in rows if float(t.get("pnl_idr", 0)) > 0]
    losses = [t for t in rows if float(t.get("pnl_idr", 0)) < 0]
    gross_profit = sum(float(t.get("pnl_idr", 0)) for t in wins)
    gross_loss = abs(sum(float(t.get("pnl_idr", 0)) for t in losses))
    returns = [float(t.get("pnl_pct", 0)) for t in rows]
    avg_win = sum(float(t.get("pnl_pct", 0)) for t in wins) / len(wins) if wins else 0.0
    avg_loss = sum(float(t.get("pnl_pct", 0)) for t in losses) / len(losses) if losses else 0.0
    expectancy = sum(returns) / len(returns) if returns else 0.0
    pf = gross_profit / gross_loss if gross_loss else (None if not gross_profit else "inf")
    return {"gross_profit_idr": round(gross_profit, 2), "gross_loss_idr": round(gross_loss, 2),
            "profit_factor": round(pf, 3) if isinstance(pf, (int, float)) else pf,
            "avg_win_pct": round(avg_win, 3), "avg_loss_pct": round(avg_loss, 3),
            "expectancy_pct": round(expectancy, 3)}


def global_expectancy_gate(wallet):
    """V21: report global performance as telemetry; it no longer blocks every new entry."""
    rows = wallet.get("trades", [])[-GLOBAL_EXPECTANCY_LOOKBACK:]
    metrics = trade_performance_metrics(rows)
    return False, metrics


def apply_ai_market_gate(signals):
    """A high-confidence bearish market-pattern veto; market labels are not trade results."""
    levels = {"NONE": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3}
    minimum = levels.get(AI_MARKET_MIN_CONFIDENCE, 2)
    for signal in signals:
        confidence = levels.get(str(signal.get("ai_confidence", "NONE")).upper(), 0)
        p15, p30 = signal.get("ai_bullish_probability_15m", signal.get("ai_win_probability")), signal.get("ai_bullish_probability_30m")
        enough = int(signal.get("ai_training_samples", 0)) >= LEARNING_MIN_GLOBAL_SAMPLES
        signal["ai_market_risk_blocked"] = bool(
            AI_MARKET_GATE_ENABLED and enough and confidence >= minimum
            and p15 is not None and p30 is not None
            and float(p15) <= AI_MARKET_MAX_PROB_15M
            and float(p30) <= AI_MARKET_MAX_PROB_30M
        )


def learning_report(wallet):
    """Evidence-based trade review; does not silently change live strategy parameters."""
    trades = wallet.get("trades", [])
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
    by_strategy = {}
    for trade in trades[-100:]:
        strategy = trade.get("strategy", "UNKNOWN")
        by_strategy.setdefault(strategy, []).append(trade)

    performance = {}
    for strategy, rows in by_strategy.items():
        wins = [t for t in rows if float(t.get("pnl_idr", 0)) > 0]
        losses = [t for t in rows if float(t.get("pnl_idr", 0)) < 0]
        gross_profit = sum(float(t.get("pnl_idr", 0)) for t in wins)
        gross_loss = abs(sum(float(t.get("pnl_idr", 0)) for t in losses))
        performance[strategy] = {
            "closed_trades": len(rows),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate_pct": round(len(wins) / len(rows) * 100, 2) if rows else 0,
            "net_pnl_idr": round(sum(float(t.get("pnl_idr", 0)) for t in rows), 2),
            "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss else (None if not gross_profit else "inf"),
            "avg_pnl_pct": round(sum(float(t.get("pnl_pct", 0)) for t in rows) / len(rows), 3) if rows else 0,
            **trade_performance_metrics(rows),
        }

    # Per-coin statistics are calculated only from completed paper trades.
    by_symbol = {}
    for trade in trades:
        by_symbol.setdefault(trade.get("symbol", "UNKNOWN"), []).append(trade)
    symbol_performance = {}
    for symbol, rows in by_symbol.items():
        wins = [t for t in rows if float(t.get("pnl_idr", 0)) > 0]
        losses = [t for t in rows if float(t.get("pnl_idr", 0)) < 0]
        gross_profit = sum(float(t.get("pnl_idr", 0)) for t in wins)
        gross_loss = abs(sum(float(t.get("pnl_idr", 0)) for t in losses))
        by_entry_path = {}
        for trade in rows:
            path = trade.get("entry_path") or ("PREMOVER_WHALE_FLOW" if "V24_PRE_MOVER" in str(trade.get("strategy", "")) else "TECHNICAL")
            if path == "V24_PRE_MOVER":
                path = "PREMOVER_WHALE_FLOW"
            elif path not in ("PREMOVER_WHALE_FLOW", "TECHNICAL", "DUAL_CONFIRMATION", "LEGACY_PRE_V25"):
                path = "TECHNICAL"
            by_entry_path.setdefault(path, []).append(trade)
        strategy_performance = {}
        for path, path_rows in by_entry_path.items():
            path_wins = [t for t in path_rows if float(t.get("pnl_idr", 0)) > 0]
            path_losses = [t for t in path_rows if float(t.get("pnl_idr", 0)) < 0]
            gp = sum(float(t.get("pnl_idr", 0)) for t in path_wins)
            gl = abs(sum(float(t.get("pnl_idr", 0)) for t in path_losses))
            strategy_performance[path] = {
                "closed_trades": len(path_rows), "wins": len(path_wins), "losses": len(path_losses),
                "win_rate_pct": round(len(path_wins) / len(path_rows) * 100, 2),
                "net_pnl_idr": round(sum(float(t.get("pnl_idr", 0)) for t in path_rows), 2),
                "profit_factor": round(gp / gl, 3) if gl else (None if not gp else "inf"),
                **trade_performance_metrics(path_rows),
            }
        mover_rows = [t for t in rows if 1 <= int(t.get("v36_entry_mover_1h_rank", 999) or 999) <= 10]
        mover_wins = [t for t in mover_rows if float(t.get("pnl_idr", 0)) > 0]
        mover_losses = [t for t in mover_rows if float(t.get("pnl_idr", 0)) < 0]
        mover_gp = sum(float(t.get("pnl_idr", 0)) for t in mover_wins)
        mover_gl = abs(sum(float(t.get("pnl_idr", 0)) for t in mover_losses))
        mover_metrics = {
            "closed_trades": len(mover_rows), "wins": len(mover_wins), "losses": len(mover_losses),
            "win_rate_pct": round(len(mover_wins) / len(mover_rows) * 100, 2) if mover_rows else None,
            "profit_factor": round(mover_gp / mover_gl, 3) if mover_gl else (None if not mover_gp else "inf"),
            "expectancy_pct": round(sum(float(t.get("pnl_pct", 0)) for t in mover_rows) / len(mover_rows), 3) if mover_rows else None,
            "net_pnl_idr": round(sum(float(t.get("pnl_idr", 0)) for t in mover_rows), 2),
        }
        symbol_performance[symbol] = {
            "top10_1h_mover_performance": mover_metrics,
            "strategy_performance": strategy_performance,
            "closed_trades": len(rows),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate_pct": round(len(wins) / len(rows) * 100, 2) if rows else 0,
            "net_pnl_idr": round(sum(float(t.get("pnl_idr", 0)) for t in rows), 2),
            "avg_pnl_pct": round(sum(float(t.get("pnl_pct", 0)) for t in rows) / len(rows), 3) if rows else 0,
            "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss else (None if not gross_profit else "inf"),
            "last_closed_at": rows[-1].get("closed_at"),
            **trade_performance_metrics(rows),
        }
    all_top10_mover_trades = [t for t in trades if 1 <= int(t.get("v36_entry_mover_1h_rank", 999) or 999) <= 10]
    top10_mover_wins = [t for t in all_top10_mover_trades if float(t.get("pnl_idr", 0)) > 0]
    top10_mover_losses = [t for t in all_top10_mover_trades if float(t.get("pnl_idr", 0)) < 0]
    top10_mover_gp = sum(float(t.get("pnl_idr", 0)) for t in top10_mover_wins)
    top10_mover_gl = abs(sum(float(t.get("pnl_idr", 0)) for t in top10_mover_losses))
    top10_mover_performance = {
        "closed_trades": len(all_top10_mover_trades), "wins": len(top10_mover_wins), "losses": len(top10_mover_losses),
        "win_rate_pct": round(len(top10_mover_wins) / len(all_top10_mover_trades) * 100, 2) if all_top10_mover_trades else None,
        "profit_factor": round(top10_mover_gp / top10_mover_gl, 3) if top10_mover_gl else (None if not top10_mover_gp else "inf"),
        "expectancy_pct": round(sum(float(t.get("pnl_pct", 0)) for t in all_top10_mover_trades) / len(all_top10_mover_trades), 3) if all_top10_mover_trades else None,
        "net_pnl_idr": round(sum(float(t.get("pnl_idr", 0)) for t in all_top10_mover_trades), 2),
    }
    symbol_performance = dict(sorted(
        symbol_performance.items(),
        key=lambda item: (item[1]["closed_trades"], item[1]["net_pnl_idr"]),
        reverse=True,
    ))

    todays = [t for t in trades if str(t.get("closed_at", "")).startswith(today)]
    day_wins = sum(1 for t in todays if float(t.get("pnl_idr", 0)) > 0)
    day_pnl = round(sum(float(t.get("pnl_idr", 0)) for t in todays), 2)
    sample = len(todays)
    if sample < 5:
        assessment = "SAMPLE_TOO_SMALL"
        notes = ["Belum cukup transaksi selesai untuk mengubah parameter secara bertanggung jawab."]
    elif day_wins / sample < 0.4 or day_pnl < 0:
        assessment = "REVIEW_REQUIRED"
        notes = ["Evaluasi setup, kondisi BTC, slippage, dan strategi dengan kerugian sebelum perubahan parameter."]
    else:
        assessment = "MONITOR"
        notes = ["Lanjutkan pengamatan; jangan menaikkan risiko hanya karena hasil harian positif."]

    return {
        "updated_at": now(),
        "agent_version": "41.0",
        "method": "v41_strategy_repair_capital_protection_forward_validation",
        "learning_description": "Profit factor, average win/loss and expectancy use completed paper trades net of simulated costs. Forward market samples are separate.",
        "not_a_predictive_probability_model": False,
        "day_wib": today,
        "day_1_review": {
            "closed_trades": sample,
            "wins": day_wins,
            "losses": sample - day_wins,
            "win_rate_pct": round(day_wins / sample * 100, 2) if sample else 0,
            "realized_pnl_idr": day_pnl,
            "assessment": assessment,
            "notes": notes,
        },
        "strategy_performance_last_100": performance,
        "overall_performance_last_50": trade_performance_metrics(trades[-50:]) | {"closed_trades": len(trades[-50:])},
        "symbol_performance": symbol_performance,
        "top10_1h_mover_performance": top10_mover_performance,
        "minimum_closed_trades_for_symbol_filter": MIN_CLOSED_TRADES_FOR_COIN_GATE,
        "total_closed_trades_available": len(trades),
        "open_positions": len(wallet.get("positions", [])),
        "learning_policy": "V41: predict entry into Top 10 1H or Top 20 24H from PREMOVER_RADAR forward labels and buy only while still outside both ranks; no chase buys after ranking. Existing coin/method expectancy tiers and Takeshi risk limits remain active.",
        "v41_strategy_repair": {
            "status": "PREMOVER_FORWARD_PREDICTION" if V41_ENTRY_ENABLED else "ENTRY_DISABLED",
            "new_entries_enabled": V41_ENTRY_ENABLED,
            "target_movers": {"1h": "Top 10", "24h": "Top 20"},
            "buy_only_before_target_rank": True,
            "minimum_top10_1h_probability": V41_MIN_TOP10_1H_PROBABILITY,
            "minimum_top20_24h_probability": V41_MIN_TOP20_24H_PROBABILITY,
            "minimum_forward_samples": V41_MIN_FORWARD_SAMPLES,
            "minimum_entry_score": V41_MIN_ENTRY_SCORE,
            "strategy_performance_scope": "last_100_completed_paper_trades; net of simulated fees and slippage",
            "forward_labels_are_not_trade_pnl": True,
            "capital_protection": "Existing positions remain under Takeshi exit/risk management; no forced portfolio liquidation.",
            "strategy_performance_last_100": performance,
            "total_closed_trades_available": len(trades),
        },
        "entry_gate_config": {"coin_min_closed_trades": MIN_CLOSED_TRADES_FOR_COIN_GATE, "coin_min_profit_factor": COIN_MIN_PROFIT_FACTOR, "global_lookback_trades": GLOBAL_EXPECTANCY_LOOKBACK, "global_min_profit_factor": GLOBAL_MIN_PROFIT_FACTOR, "global_min_expectancy_pct": GLOBAL_MIN_EXPECTANCY_PCT, "ai_market_gate_enabled": AI_MARKET_GATE_ENABLED},
    }


def save_learning(wallet):
    previous = load(LEARNING, {})
    report = learning_report(wallet)
    history = previous.get("daily_history", []) if isinstance(previous, dict) else []
    day = report["day_wib"]
    history = [item for item in history if item.get("day_wib") != day]
    history.append(report["day_1_review"] | {"day_wib": day, "updated_at": report["updated_at"]})
    report["daily_history"] = history[-90:]
    report["market_learning"] = previous.get("market_learning", {}) if isinstance(previous, dict) else {}
    market = report["market_learning"]
    for achievement in market.get("top10_1h_achievements", []):
        coin_stats = report.get("symbol_performance", {}).get(achievement.get("symbol"), {})
        mover_stats = coin_stats.get("top10_1h_mover_performance", {})
        achievement["trade_closed_count"] = int(mover_stats.get("closed_trades", 0) or 0)
        achievement["trade_win_rate_pct"] = mover_stats.get("win_rate_pct")
        achievement["trade_expectancy_pct"] = mover_stats.get("expectancy_pct")
        achievement["trade_profit_factor"] = mover_stats.get("profit_factor")
        achievement["trade_net_pnl_idr"] = mover_stats.get("net_pnl_idr", 0)
    sample_rows = market.get("samples", [])
    by_coin_samples = {}
    for sample in sample_rows:
        if int(sample.get("horizon_minutes", 15)) != 15:
            continue
        by_coin_samples.setdefault(sample.get("symbol"), []).append(sample)
    all_symbols = set(report.get("symbol_performance", {})) | set(market.get("tracked_symbols", [])) | set(by_coin_samples)
    for symbol in all_symbols:
        rows = report.setdefault("symbol_performance", {}).setdefault(symbol, {
            "closed_trades": 0, "wins": 0, "losses": 0, "win_rate_pct": 0,
            "net_pnl_idr": 0, "avg_pnl_pct": 0, "profit_factor": None, "last_closed_at": None,
        })
        labelled = by_coin_samples.get(symbol, [])
        rows_count = len(labelled)
        rows["ai_samples_15m"] = rows_count
        rows["ai_bullish_rate_15m_pct"] = round(sum(int(x.get("label_bullish", 0)) for x in labelled) / rows_count * 100, 1) if rows_count else None
        rows["ai_avg_forward_net_15m_pct"] = round(sum(float(x.get("forward_return_net_pct", 0)) for x in labelled) / rows_count, 3) if rows_count else None
    report["ai_learning_summary"] = {
        "tracked_symbols_limit": LEARNING_SYMBOL_LIMIT,
        "tracked_symbols": market.get("tracked_symbols", []),
        "labelled_samples": len(sample_rows),
        "pending_observations": len(market.get("pending", [])),
        "newly_labelled_this_scan": market.get("newly_labelled_this_scan", 0),
        "model": "distance_weighted_nearest_patterns",
        "per_coin_min_samples": LEARNING_MIN_COIN_SAMPLES,
        "global_min_samples": LEARNING_MIN_GLOBAL_SAMPLES,
    }
    save(LEARNING, report)
    return report


def update_wallet_summary(wallet, rate, price_map):
    total_equity = equity(wallet, price_map, rate)
    initial = float(wallet["initial_cash_idr"])
    closed_trades = wallet["trades"]
    closed_count = len(closed_trades)
    wins = sum(1 for trade in closed_trades if trade["pnl_idr"] > 0)
    daily = v33_daily_metrics(wallet, price_map, rate)
    summary = {
        "v33_daily_pnl_idr": daily["pnl_idr"],
        "v33_daily_realized_pnl_idr": daily["realized_pnl_idr"],
        "v33_daily_unrealized_pnl_idr": daily["unrealized_pnl_idr"],
        "v33_daily_entry_notional_idr": daily["entry_notional_idr"],
        "v33_daily_loss_limit_idr": daily["loss_limit_idr"],
        "v33_daily_loss_used_pct": daily["loss_used_pct"],
        "v33_daily_stop_triggered": bool(wallet.get("v33_daily_stop_triggered", False)),
        "open_stop_risk_idr": round(sum(float(p.get("risk_amount_idr", float(p.get("entry_total_idr", 0)) * V34_FIXED_SL_PCT) or 0) for p in wallet.get("positions", [])), 2),
        "portfolio_risk_cap_idr": round(initial * V36_PORTFOLIO_RISK_CAP_PCT, 2),
        "portfolio_risk_cap_pct": round(V36_PORTFOLIO_RISK_CAP_PCT * 100, 2),
        "portfolio_stop_risk_used_pct": round((sum(float(p.get("risk_amount_idr", float(p.get("entry_total_idr", 0)) * V34_FIXED_SL_PCT) or 0) for p in wallet.get("positions", [])) / initial * 100), 2) if initial else 0,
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
        "initial_cash_usd": wallet.get("initial_cash_usd", INITIAL_CASH_USD),
    }
    wallet.setdefault("equity_history", []).append({
        "timestamp": now(),
        "equity_idr": summary["equity_idr"],
        "cash_idr": summary["cash_idr"],
        "total_pnl_idr": summary["total_pnl_idr"],
        "total_pnl_pct": summary["total_pnl_pct"],
    })
    wallet["equity_history"] = wallet["equity_history"][-2000:]
    wallet["schema_version"] = 2
    wallet["updated_at"] = now()
    wallet["last_run"] = summary
    save(WALLET, wallet)
    save_learning(wallet)
    print("[DONE]", json.dumps(summary, ensure_ascii=False))
    return summary

def scan(rate, extra_symbols=None):
    tickers = universe()
    present = {row["symbol"] for row in tickers}
    # Always re-analyze held symbols, even if they fall outside the top-volume universe.
    for symbol in sorted(set(extra_symbols or []) - present):
        try:
            row = api("/api/v3/ticker/24hr", {"symbol": symbol})
            tickers.append({
                "symbol": symbol,
                "base_asset": symbol[:-4] if symbol.endswith("USDT") else symbol,
                "quote_volume": float(row.get("quoteVolume", 0)),
                "change24": float(row.get("priceChangePercent", 0)),
                "last": float(row.get("lastPrice", 0)),
            })
        except Exception as error:
            print(f"[WARN] Held pair analysis {symbol}: {error}", file=sys.stderr)
    print(f"[INFO] Scan {len(tickers)} eligible pairs including held positions")
    print(
        f"[INFO] History: {KLINES_5M_LIMIT} x 5m candles + "
        f"{KLINES_1H_LIMIT} x 1h candles (completed candles only)"
    )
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
        time.sleep(0.06)

    results.sort(
        key=lambda row: (
            bool(row.get("v17_entry_ready")),
            float(row.get("v17_score", 0)),
            row["status"] in ("SETUP KUAT", "SETUP REBOUND"),
            max(row["momentum_score"], row["rebound_score"]),
            row["quote_volume_build_ratio"],
        ),
        reverse=True,
    )
    # Keep detailed OHLC chart payloads only for the dashboard shortlist.
    for row in results[MAX_SIGNALS:]:
        row.pop("chart", None)
    return results, len(tickers)


def recent_stop_cooldown(wallet, symbol):
    """Avoid immediately re-buying a symbol that was just stopped out."""
    if REENTRY_COOLDOWN_MINUTES <= 0:
        return False
    cutoff = datetime.now(timezone.utc).timestamp() - REENTRY_COOLDOWN_MINUTES * 60
    for trade in reversed(wallet.get("trades", [])):
        if trade.get("symbol") != symbol or trade.get("exit_reason") not in ("STOP_LOSS", "TRAILING_STOP"):
            continue
        try:
            closed = datetime.fromisoformat(trade["closed_at"].replace("Z", "+00:00")).timestamp()
            return closed >= cutoff
        except Exception:
            return False
    return False


def momentum_is_strong(signal):
    """Continuation strength; deliberately independent of the no-chase entry label."""
    return (
        float(signal.get("momentum_score", 0)) >= MIN_SCORE
        and float(signal.get("rvol", 0)) >= MIN_MOMENTUM_ENTRY_RVOL
        and signal.get("trend_1h") == "BULLISH"
        and float(signal.get("buy_pressure_pct", 0)) >= 55.0
        and float(signal.get("return_15m_pct", 0)) >= 0.3
        and float(signal.get("return_30m_pct", 0)) >= 0.6
    )


def apply_symbol_learning(signals, wallet):
    """Filter coins using net expectancy and profit factor, never win rate alone."""
    stats_by_symbol = learning_report(wallet).get("symbol_performance", {})
    for signal in signals:
        stats = stats_by_symbol.get(signal.get("symbol"), {})
        methods = stats.get("strategy_performance", {})
        def method_block(path):
            row = methods.get(path, {})
            count = int(row.get("closed_trades", 0))
            expectancy = float(row.get("expectancy_pct", row.get("avg_pnl_pct", 0)))
            pf = row.get("profit_factor")
            weak_pf = pf not in (None, "inf") and float(pf) < COIN_MIN_PROFIT_FACTOR
            return count >= MIN_CLOSED_TRADES_FOR_COIN_GATE and weak_pf and expectancy < 0
        signal["coin_learning"] = {
            "closed_trades": int(stats.get("closed_trades", 0)),
            "technical": methods.get("TECHNICAL", {}),
            "premover_whale_flow": methods.get("PREMOVER_WHALE_FLOW", {}),
            "status": "METHOD_SPECIFIC_LEARNING",
        }
        signal["learning_blocked"] = method_block("TECHNICAL")
        signal["premover_learning_blocked"] = method_block("PREMOVER_WHALE_FLOW")



LEARNING_FEATURE_KEYS = (
    "momentum_score", "rebound_score", "rsi_5m", "rvol", "buy_pressure_pct",
    "rsi_15m", "trend_15m_bullish", "trend_1h_bullish", "ema20_distance_15m_pct",
    "macd_hist_5m_pct", "support_distance_15m_pct", "v17_score",
    "buy_pressure_change_pct", "v24_whale_flow_score", "v24_quote_volume_acceleration_15m",
    "v26_accumulation_quality_score", "v26_flow_pressure_delta_pct",
    "v26_quote_acceleration_3x5m", "v26_compression_range_pct",
    "return_15m_pct", "return_30m_pct", "change_24h_pct", "return_1h_pct", "change_7d_pct", "change_30d_pct",
    "distance_from_24h_low_pct", "range_12_candles_pct",
    "quote_volume_build_ratio", "trend_bullish", "rebound_confirmed", "is_breakout",
)
LEARNING_SYMBOL_LIMIT = int(os.getenv("LEARNING_SYMBOL_LIMIT", "150"))
LEARNING_MIN_COIN_SAMPLES = int(os.getenv("LEARNING_MIN_COIN_SAMPLES", "8"))
LEARNING_MIN_GLOBAL_SAMPLES = int(os.getenv("LEARNING_MIN_GLOBAL_SAMPLES", "60"))
LEARNING_MAX_SAMPLES = int(os.getenv("LEARNING_MAX_SAMPLES", "10000"))


def learning_features(signal):
    reasons = signal.get("reasons") or []
    raw = {
        "momentum_score": signal.get("momentum_score", 0),
        "rebound_score": signal.get("rebound_score", 0),
        "rsi_5m": signal.get("rsi_5m", 50),
        "rvol": signal.get("rvol", 0),
        "buy_pressure_pct": signal.get("buy_pressure_pct", 50),
        "buy_pressure_change_pct": signal.get("buy_pressure_change_pct", 0),
        "v24_whale_flow_score": signal.get("v24_whale_flow_score", 0),
        "v24_quote_volume_acceleration_15m": signal.get("v24_quote_volume_acceleration_15m", 0),
        "v26_accumulation_quality_score": signal.get("v26_accumulation_quality_score", 0),
        "v26_flow_pressure_delta_pct": signal.get("v26_flow_pressure_delta_pct", 0),
        "v26_quote_acceleration_3x5m": signal.get("v26_quote_acceleration_3x5m", 0),
        "v26_compression_range_pct": signal.get("v26_compression_range_pct", 0),
        "return_15m_pct": signal.get("return_15m_pct", 0),
        "return_30m_pct": signal.get("return_30m_pct", 0),
        "change_24h_pct": signal.get("change_24h_pct", 0),
        "return_1h_pct": signal.get("return_1h_pct", 0),
        "change_7d_pct": signal.get("change_7d_pct", 0),
        "change_30d_pct": signal.get("change_30d_pct", 0),
        "distance_from_24h_low_pct": signal.get("distance_from_24h_low_pct", 0),
        "range_12_candles_pct": signal.get("range_12_candles_pct", 0),
        "quote_volume_build_ratio": signal.get("quote_volume_build_ratio", 1),
        "trend_bullish": int(signal.get("trend_1h") == "BULLISH"),
        "rebound_confirmed": int(bool(signal.get("rebound_confirmed"))),
        "is_breakout": int(any("Breakout high" in str(x) for x in reasons)),
        "rsi_15m": signal.get("rsi_15m", 50),
        "trend_15m_bullish": int(signal.get("trend_15m") == "BULLISH"),
        "trend_1h_bullish": int(signal.get("trend_1h") == "BULLISH"),
        "ema20_distance_15m_pct": signal.get("ema20_distance_15m_pct", 0),
        "macd_hist_5m_pct": signal.get("macd_hist_5m_pct", 0),
        "support_distance_15m_pct": signal.get("support_distance_15m_pct", 0),
        "v17_score": signal.get("v17_score", 0),
    }
    return {k: round(float(raw[k] or 0), 6) for k in LEARNING_FEATURE_KEYS}


def v40_is_tracking_candidate(signal):
    """Track early-flow/radar candidates even when they are not eligible for paper entry."""
    return bool(
        signal.get("v24_pre_mover_candidate")
        or float(signal.get("v26_accumulation_quality_score", 0) or 0) >= 35
        or signal.get("v38_orderbook_checked")
        or (signal.get("mover_1h_rank") is not None and int(signal.get("mover_1h_rank") or 999) <= 3)
        or (signal.get("mover_24h_rank") is not None and int(signal.get("mover_24h_rank") or 999) <= 5)
    )


def collect_learning_observations(signals):
    """Track general leaders plus the top 10 24h and 1h gainers; labels are forward net returns."""
    previous = load(LEARNING, {})
    if not isinstance(previous, dict):
        previous = {}
    market = previous.get("market_learning", {})
    pending = market.get("pending", []) if isinstance(market, dict) else []
    samples = market.get("samples", []) if isinstance(market, dict) else []
    current = {x.get("symbol"): float(x.get("price_usdt") or 0) for x in signals}
    stamp = datetime.now(timezone.utc)
    top_24h = sorted(signals, key=lambda x: float(x.get("change_24h_pct", -999)), reverse=True)[:20]
    top_1h = sorted(signals, key=lambda x: float(x.get("return_1h_pct", -999)), reverse=True)[:20]
    top24_symbols = [x.get("symbol") for x in top_24h]
    top1_symbols = [x.get("symbol") for x in top_1h]
    top5_symbols = top24_symbols[:5]
    top3_symbols = top1_symbols[:3]
    top10_1h = top_1h[:10]
    top10_symbols = [x.get("symbol") for x in top10_1h]
    rank_by_symbol = {x.get("symbol"): rank for rank, x in enumerate(top_1h, 1)}
    rank24_by_symbol = {x.get("symbol"): rank for rank, x in enumerate(top_24h, 1)}
    mover_1h_stats = market.get("top10_1h_stats", {}) if isinstance(market, dict) else {}
    for rank, item in enumerate(top10_1h, 1):
        symbol = item.get("symbol")
        if not symbol:
            continue
        record = mover_1h_stats.setdefault(symbol, {
            "top10_1h_appearances": 0, "first_seen_at": stamp.isoformat(timespec="seconds"),
            "best_rank": rank, "rank_sum": 0, "current_streak_scans": 0,
        })
        previous_seen = record.get("last_seen_at")
        try:
            gap_minutes = (stamp - datetime.fromisoformat(previous_seen.replace("Z", "+00:00")).astimezone(timezone.utc)).total_seconds() / 60 if previous_seen else 999
        except (ValueError, TypeError):
            gap_minutes = 999
        record["current_streak_scans"] = int(record.get("current_streak_scans", 0)) + 1 if gap_minutes <= 10 else 1
        record["top10_1h_appearances"] = int(record.get("top10_1h_appearances", 0)) + 1
        record["best_rank"] = min(int(record.get("best_rank", rank)), rank)
        record["rank_sum"] = int(record.get("rank_sum", 0)) + rank
        record["last_rank"] = rank
        record["last_seen_at"] = stamp.isoformat(timespec="seconds")
    for item in signals:
        symbol = item.get("symbol")
        item["mover_1h_rank"] = rank_by_symbol.get(symbol)
        item["mover_24h_rank"] = rank24_by_symbol.get(symbol)
        item["top5_24h_rank"] = rank24_by_symbol.get(symbol) if (rank24_by_symbol.get(symbol) or 999) <= 5 else None
        item["top3_1h_rank"] = rank_by_symbol.get(symbol) if (rank_by_symbol.get(symbol) or 999) <= 3 else None
        item["top10_1h_appearances"] = int(mover_1h_stats.get(symbol, {}).get("top10_1h_appearances", 0))
    mover_history = market.get("mover_history", []) if isinstance(market, dict) else []
    mover_history.append({"observed_at": stamp.isoformat(timespec="seconds"), "top1h": top1_symbols, "top3_1h": top3_symbols, "top10_1h": top10_symbols, "top24h": top24_symbols, "top5_24h": top5_symbols})
    history_cutoff = stamp - timedelta(hours=24, minutes=10)
    mover_history = [
        row for row in mover_history
        if datetime.fromisoformat(row.get("observed_at", "").replace("Z", "+00:00")).astimezone(timezone.utc) >= history_cutoff
    ]
    kept, added = [], 0
    for item in pending:
        try:
            started = datetime.fromisoformat(item["observed_at"].replace("Z", "+00:00"))
            elapsed = (stamp - started.astimezone(timezone.utc)).total_seconds() / 60
            horizon = int(item.get("horizon_minutes", 15))
        except (ValueError, TypeError, KeyError):
            continue
        price = current.get(item.get("symbol"))
        if price and elapsed >= horizon:
            gross = (price / float(item["entry_price"]) - 1) * 100
            net = gross - 2 * COST * 100
            sample = {
                "sample_id": item["sample_id"], "symbol": item["symbol"],
                "asset_class": "CRYPTO", "horizon_minutes": horizon,
                "ranking_type": item.get("ranking_type", "GENERAL"),
                "observed_at": item["observed_at"], "labelled_at": now(),
                "features": item["features"], "forward_return_gross_pct": round(gross, 4),
                "forward_return_net_pct": round(net, 4), "label_bullish": int(net > 0.0),
            }
            if item.get("ranking_type") == "PREMOVER_RADAR" and horizon in (60, 1440):
                symbol = item.get("symbol")
                started_utc = started.astimezone(timezone.utc)
                window_end = started_utc + timedelta(minutes=horizon)
                future_rows = []
                for snapshot in mover_history:
                    snapshot_at = datetime.fromisoformat(snapshot["observed_at"].replace("Z", "+00:00")).astimezone(timezone.utc)
                    if started_utc < snapshot_at <= window_end:
                        future_rows.append(snapshot)
                if horizon == 60:
                    future_mover = any(symbol in row.get("top1h", []) for row in future_rows)
                    future_top10 = any(symbol in row.get("top10_1h", row.get("top1h", [])[:10]) for row in future_rows)
                    sample["label_future_top1h"] = int(future_mover and not item.get("already_top1h", False))
                    sample["label_future_top10_1h"] = int(future_top10 and not item.get("already_top10_1h", False))
                    future_top3 = any(symbol in row.get("top3_1h", row.get("top1h", [])[:3]) for row in future_rows)
                    sample["label_future_top3_1h"] = int(future_top3 and not item.get("already_top3_1h", False))
                else:
                    future_mover = any(symbol in row.get("top24h", []) for row in future_rows)
                    sample["label_future_top24h"] = int(future_mover and not item.get("already_top24h", False))
                    sample["label_future_top20_24h"] = sample["label_future_top24h"]
                    future_top5 = any(symbol in row.get("top5_24h", row.get("top24h", [])[:5]) for row in future_rows)
                    sample["label_future_top5_24h"] = int(future_top5 and not item.get("already_top5_24h", False))
            samples.append(sample)
            added += 1
        elif elapsed <= horizon + 25:
            kept.append(item)
    for sample in samples:
        if "forward_return_gross_pct" in sample:
            net = float(sample["forward_return_gross_pct"]) - 2 * COST * 100
            sample["forward_return_net_pct"] = round(net, 4)
            sample["label_bullish"] = int(net > 0.0)
            sample["cost_model"] = "V22_FEE_SLIPPAGE"

    selected_general = sorted(
        signals, key=lambda x: (float(x.get("score", 0)), float(x.get("rvol", 0))), reverse=True
    )[:LEARNING_SYMBOL_LIMIT]
    ranked = {}
    for signal in selected_general:
        ranked[(signal.get("symbol"), "GENERAL")] = signal
    for signal in top_24h:
        ranked[(signal.get("symbol"), "GAIN_24H")] = signal
    for signal in top_1h:
        ranked[(signal.get("symbol"), "GAIN_1H")] = signal
    premover_cohort = sorted(
        [x for x in signals if x.get("v24_pre_mover_candidate")],
        key=lambda x: float(x.get("v24_whale_flow_score", 0)), reverse=True
    )[:LEARNING_SYMBOL_LIMIT]
    technical_cohort = sorted(
        [x for x in signals if v26_technical_entry_ok(x)],
        key=lambda x: (float(x.get("v17_score", 0)), float(x.get("rvol", 0))), reverse=True
    )[:LEARNING_SYMBOL_LIMIT]
    # Mover Radar records early-flow leaders even before they qualify for an automatic entry.
    radar_cohort = sorted(
        [x for x in signals if v40_is_tracking_candidate(x)],
        key=lambda x: (
            float(x.get("ai_future_top3_1h_probability") or -1),
            float(x.get("ai_future_top5_24h_probability") or -1),
            float(x.get("v38_orderbook_taker_buy_pct", x.get("buy_pressure_pct", 0)) or 0),
            float(x.get("v26_accumulation_quality_score", 0) or 0),
            float(x.get("v24_whale_flow_score", 0) or 0),
            float(x.get("rvol", 0) or 0),
        ), reverse=True
    )[:min(200, LEARNING_SYMBOL_LIMIT)]
    for signal in premover_cohort:
        ranked[(signal.get("symbol"), "PREMOVER_WHALE_FLOW")] = signal
    for signal in technical_cohort:
        ranked[(signal.get("symbol"), "TECHNICAL")] = signal
    for signal in radar_cohort:
        ranked[(signal.get("symbol"), "PREMOVER_RADAR")] = signal

    bucket = int(stamp.timestamp() // 300)
    for (symbol, ranking_type), signal in ranked.items():
        price = float(signal.get("price_usdt") or 0)
        if not symbol or price <= 0 or any(
            x.get("symbol") == symbol and x.get("bucket") == bucket
            and x.get("ranking_type", "GENERAL") == ranking_type for x in kept
        ):
            continue
        horizons = ((15, 3), (30, 6), (60, 6), (1440, 12)) if ranking_type == "PREMOVER_RADAR" else ((15, 3), (30, 6), (60, 12))
        for horizon, cadence in horizons:
            if bucket % cadence != 0:
                continue
            if ranking_type == "PREMOVER_RADAR" and horizon == 60 and symbol in top3_symbols:
                continue
            if ranking_type == "PREMOVER_RADAR" and horizon == 1440 and symbol in top5_symbols:
                continue
            kept.append({
                "sample_id": f"{symbol}:{ranking_type}:{bucket}:{horizon}",
                "symbol": symbol, "bucket": bucket, "ranking_type": ranking_type,
                "observed_at": stamp.isoformat(timespec="seconds"), "entry_price": price,
                "horizon_minutes": horizon, "features": learning_features(signal),
                "candidate_source": "RADAR_FLOW_OR_MOVER_COHORT" if ranking_type == "PREMOVER_RADAR" else ranking_type,
                "whale_flow_snapshot": {
                    "taker_buy_share_pct": signal.get("buy_pressure_pct"),
                    "taker_buy_delta_pct": signal.get("buy_pressure_change_pct"),
                    "quote_acceleration": signal.get("v26_quote_acceleration_3x5m", signal.get("v24_quote_volume_acceleration_15m")),
                    "whale_flow_score": signal.get("v24_whale_flow_score"),
                    "orderbook_bid_share_pct": signal.get("v38_orderbook_bid_share_pct"),
                    "orderbook_taker_buy_pct": signal.get("v38_orderbook_taker_buy_pct"),
                    "orderbook_spread_pct": signal.get("v38_orderbook_spread_pct"),
                    "orderbook_depth_usdt": signal.get("v38_orderbook_depth_usdt"),
                    "orderbook_confirmed": bool(signal.get("v38_orderbook_confirmed")),
                },
                "already_top1h": symbol in top1_symbols, "already_top10_1h": symbol in top10_symbols,
                "already_top3_1h": symbol in top3_symbols, "already_top5_24h": symbol in top5_symbols,
                "already_top24h": symbol in top24_symbols,
            })
    market = {
        "schema_version": 7, "agent_version": "41.0", "method": "V41 predictive pre-mover learning: future Top 10 1H / Top 20 24H before rank membership", 
        "tracked_symbols_limit": LEARNING_SYMBOL_LIMIT,
        "tracked_symbols": [x.get("symbol") for x in selected_general],
        "top_gainers_24h": [x.get("symbol") for x in top_24h],
        "top_gainers_1h": [x.get("symbol") for x in top_1h],
        "top10_1h_achievements": [
            {"symbol": symbol, **stats} for symbol, stats in sorted(
                mover_1h_stats.items(),
                key=lambda pair: int(pair[1].get("top10_1h_appearances", 0)), reverse=True
            )[:200]
        ],
        "top10_1h_stats": mover_1h_stats,
        "top_premover": [x.get("symbol") for x in premover_cohort],
        "top_technical": [x.get("symbol") for x in technical_cohort],
        "mover_radar_watchlist": [
            {"symbol": x.get("symbol"), "score": x.get("v26_accumulation_quality_score"),
             "return_1h_pct": x.get("return_1h_pct"), "change_24h_pct": x.get("change_24h_pct"),
             "whale_flow_score": x.get("v24_whale_flow_score"),
             "taker_buy_share_pct": x.get("buy_pressure_pct"),
             "orderbook_bid_share_pct": x.get("v38_orderbook_bid_share_pct"),
             "orderbook_taker_buy_pct": x.get("v38_orderbook_taker_buy_pct"),
             "orderbook_spread_pct": x.get("v38_orderbook_spread_pct"),
             "tracking_reason": "FLOW/RADAR/MOVER"}
            for x in radar_cohort
        ],
        "v41_pre_mover_targets": {"top10_1h": True, "top20_24h": True, "entry_must_precede_rank": True},
        "v40_tracking": {
            "candidate_count": len(radar_cohort),
            "tracked_even_without_buy": True,
            "entry_policy": "Learning is unconditional for tracked candidates; paper BUY still requires the existing independent entry and Takeshi risk gates.",
            "whale_data_limit": "Public Binance aggregate trades and order-book snapshots are flow proxies, not wallet identity or confirmed whale ownership.",
        },
        "pending": kept[-7000:], "samples": samples[-LEARNING_MAX_SAMPLES:],
        "mover_history": mover_history[-300:],
        "newly_labelled_this_scan": added, "last_collection_at": now(),
        "label_rule": "PREMOVER_RADAR candidates are labelled only when they enter Top 10 1H or Top 20 24H after observation; already-ranked candidates are negative for new-entry eligibility. Ranking universe is the analyzed Binance Spot USDT universe.",
        "cost_model": {"fee_per_side_pct": FEE_PER_SIDE * 100, "slippage_per_side_pct": SLIPPAGE_PER_SIDE * 100, "round_trip_pct": 2 * COST * 100},
    }
    previous["market_learning"] = market
    save(LEARNING, previous)
    return market

def _learning_vector(features):
    scales = {
        "momentum_score": 35, "rebound_score": 35, "rsi_5m": 25, "rvol": 2,
        "buy_pressure_pct": 20, "buy_pressure_change_pct": 8,
        "v24_whale_flow_score": 35, "v24_quote_volume_acceleration_15m": 1.5,
        "v26_accumulation_quality_score": 35, "v26_flow_pressure_delta_pct": 8,
        "v26_quote_acceleration_3x5m": 1.5, "v26_compression_range_pct": 3,
        "return_15m_pct": 2, "return_30m_pct": 4, "change_24h_pct": 15,
        "return_1h_pct": 5,
        "change_7d_pct": 20, "change_30d_pct": 35, "distance_from_24h_low_pct": 10,
        "range_12_candles_pct": 5, "quote_volume_build_ratio": 1.5,
        "trend_bullish": 1, "rebound_confirmed": 1, "is_breakout": 1,
        "rsi_15m": 25, "trend_15m_bullish": 1, "trend_1h_bullish": 1,
        "ema20_distance_15m_pct": 3, "macd_hist_5m_pct": 0.5,
        "support_distance_15m_pct": 5, "v17_score": 35,
    }
    return [max(-3, min(3, float(features.get(k, 0) or 0) / scales[k])) for k in LEARNING_FEATURE_KEYS]


def predict_pattern_probability(samples, signal, horizon=15, ranking_type=None):
    symbol = signal.get("symbol")
    cohort = [x for x in samples if ranking_type is None or x.get("ranking_type", "GENERAL") == ranking_type]
    own = [x for x in cohort if x.get("symbol") == symbol and int(x.get("horizon_minutes", 15)) == horizon]
    pool = [x for x in cohort if int(x.get("horizon_minutes", 15)) == horizon]
    if len(own) >= LEARNING_MIN_COIN_SAMPLES and len({x.get("label_bullish") for x in own}) > 1:
        training, source = own, "PER_COIN"
    elif len(pool) >= LEARNING_MIN_GLOBAL_SAMPLES and len({x.get("symbol") for x in pool}) >= 10 and len({x.get("label_bullish") for x in pool}) > 1:
        training, source = pool, "CROSS_COIN"
    else:
        return {"status": "COLLECTING", "samples": len(own), "probability": None, "confidence": "NONE", "source": "NONE"}
    target = _learning_vector(learning_features(signal))
    neighbours = []
    for sample in training:
        vector = _learning_vector(sample.get("features", {}))
        distance = sum((a - b) ** 2 for a, b in zip(target, vector)) ** 0.5
        neighbours.append((distance, 1 / (0.15 + distance), int(sample.get("label_bullish", 0))))
    neighbours.sort(key=lambda x: x[0])
    nearest = neighbours[:min(25, len(neighbours))]
    weight_sum = sum(x[1] for x in nearest)
    weighted_positive = sum(x[1] * x[2] for x in nearest)
    base_rate = sum(int(x.get("label_bullish", 0)) for x in training) / max(len(training), 1)
    # Light prior smoothing prevents brittle 0%/100% outputs on small local neighbourhoods.
    probability = (weighted_positive + 2.0 * base_rate) / (weight_sum + 2.0) if weight_sum else base_rate
    positive = sum(int(x.get("label_bullish", 0)) for x in training)
    negative = len(training) - positive
    confidence = "HIGH" if len(training) >= 200 and positive >= 20 and negative >= 20 else ("MEDIUM" if len(training) >= 60 and positive >= 8 and negative >= 8 else "LOW")
    return {"status": "READY", "samples": len(training), "probability": round(probability, 4), "confidence": confidence, "source": source, "neighbours": len(nearest)}


def ai_training_model(wallet):
    """Small online logistic model trained only on completed paper-trade outcomes."""
    rows = []
    for trade in wallet.get("trades", []):
        feat = trade.get("entry_features")
        if not isinstance(feat, dict) or "pnl_pct" not in trade:
            continue
        x = [
            max(-2.0, min(2.0, (float(feat.get("momentum_score", 50)) - 50) / 25)),
            max(-2.0, min(2.0, (float(feat.get("rvol", 1)) - 1) / 1.5)),
            max(-2.0, min(2.0, (float(feat.get("buy_pressure_pct", 50)) - 50) / 15)),
            max(-2.0, min(2.0, float(feat.get("return_15m_pct", 0)) / 1.5)),
            max(-2.0, min(2.0, float(feat.get("return_30m_pct", 0)) / 3.0)),
        ]
        rows.append((x, 1.0 if float(trade.get("pnl_pct", 0)) > 0 else 0.0))
    if len(rows) < 20 or len({y for _, y in rows}) < 2:
        return {"status": "COLD_START", "samples": len(rows), "weights": None}
    weights = [0.0] * 6
    for _ in range(350):
        grad = [0.0] * 6
        for x, y in rows:
            z = max(-20.0, min(20.0, weights[0] + sum(weights[i+1] * x[i] for i in range(5))))
            p = 1.0 / (1.0 + __import__("math").exp(-z))
            error = p - y
            grad[0] += error
            for i in range(5):
                grad[i+1] += error * x[i]
        rate = 0.08 / len(rows)
        for i in range(6):
            weights[i] -= rate * (grad[i] + (0.02 * weights[i] if i else 0))
    return {"status": "TRAINED", "samples": len(rows), "weights": weights}


def predict_future_mover_probability(samples, signal, horizon, label_key):
    """Nearest-pattern estimate for a radar candidate entering a future Top-20 mover list."""
    cohort = [
        row for row in samples
        if row.get("ranking_type") == "PREMOVER_RADAR"
        and int(row.get("horizon_minutes", 0)) == horizon
        and label_key in row
    ]
    symbol = signal.get("symbol")
    own = [row for row in cohort if row.get("symbol") == symbol]
    training = own if len(own) >= LEARNING_MIN_COIN_SAMPLES and len({row[label_key] for row in own}) > 1 else cohort
    labels = {int(row[label_key]) for row in training}
    if len(training) < 40 or len(labels) < 2:
        return {"probability": None, "samples": len(own), "confidence": "NONE", "status": "COLLECTING"}
    target = _learning_vector(learning_features(signal))
    neighbours = []
    for row in training:
        vector = _learning_vector(row.get("features", {}))
        distance = sum((a - b) ** 2 for a, b in zip(target, vector)) ** 0.5
        neighbours.append((distance, 1 / (0.15 + distance), int(row[label_key])))
    neighbours.sort(key=lambda row: row[0])
    nearest = neighbours[:min(35, len(neighbours))]
    weight = sum(row[1] for row in nearest)
    positive = sum(row[1] * row[2] for row in nearest)
    base = sum(int(row[label_key]) for row in training) / len(training)
    probability = (positive + 3 * base) / (weight + 3) if weight else base
    confidence = "HIGH" if len(training) >= 250 else ("MEDIUM" if len(training) >= 80 else "LOW")
    return {"probability": round(probability, 4), "samples": len(training), "confidence": confidence, "status": "READY"}


def apply_ai_predictions(signals, wallet, market_learning=None):
    samples = (market_learning or {}).get("samples", [])
    for signal in signals:
        prediction = predict_pattern_probability(samples, signal, 15)
        prediction_30m = predict_pattern_probability(samples, signal, 30)
        prediction_60m = predict_pattern_probability(samples, signal, 60)
        gain24 = predict_pattern_probability(samples, signal, 15, "GAIN_24H")
        gain1h = predict_pattern_probability(samples, signal, 15, "GAIN_1H")
        future_top1h = predict_future_mover_probability(samples, signal, 60, "label_future_top1h")
        future_top24h = predict_future_mover_probability(samples, signal, 1440, "label_future_top20_24h")
        future_top10_1h = predict_future_mover_probability(samples, signal, 60, "label_future_top10_1h")
        future_top20_24h = predict_future_mover_probability(samples, signal, 1440, "label_future_top24h")
        future_top3_1h = predict_future_mover_probability(samples, signal, 60, "label_future_top3_1h")
        future_top5_24h = predict_future_mover_probability(samples, signal, 1440, "label_future_top5_24h")
        premover_ai = {h: predict_pattern_probability(samples, signal, h, "PREMOVER_WHALE_FLOW") for h in (15, 30, 60)}
        technical_ai = {h: predict_pattern_probability(samples, signal, h, "TECHNICAL") for h in (15, 30, 60)}
        for horizon in (15, 30, 60):
            signal[f"ai_premover_probability_{horizon}m"] = premover_ai[horizon]["probability"]
            signal[f"ai_technical_probability_{horizon}m"] = technical_ai[horizon]["probability"]
        signal["ai_premover_samples"] = premover_ai[15]["samples"]
        signal["ai_technical_samples"] = technical_ai[15]["samples"]
        signal["ai_gain24h_probability_15m"] = gain24["probability"]
        signal["ai_gain24h_samples"] = gain24["samples"]
        signal["ai_gain1h_probability_15m"] = gain1h["probability"]
        signal["ai_gain1h_samples"] = gain1h["samples"]
        signal["ai_future_top1h_probability"] = future_top1h["probability"]
        signal["ai_future_top1h_samples"] = future_top1h["samples"]
        signal["ai_future_top24h_probability"] = future_top24h["probability"]
        signal["ai_future_top24h_samples"] = future_top24h["samples"]
        signal["ai_future_top10_1h_probability"] = future_top10_1h["probability"]
        signal["ai_future_top10_1h_samples"] = future_top10_1h["samples"]
        signal["ai_future_top10_1h_confidence"] = future_top10_1h["confidence"]
        signal["ai_future_top20_24h_probability"] = future_top20_24h["probability"]
        signal["ai_future_top20_24h_samples"] = future_top20_24h["samples"]
        signal["ai_future_top20_24h_confidence"] = future_top20_24h["confidence"]
        signal["ai_future_top3_1h_probability"] = future_top3_1h["probability"]
        signal["ai_future_top3_1h_samples"] = future_top3_1h["samples"]
        signal["ai_future_top3_1h_confidence"] = future_top3_1h["confidence"]
        signal["ai_future_top5_24h_probability"] = future_top5_24h["probability"]
        signal["ai_future_top5_24h_samples"] = future_top5_24h["samples"]
        signal["ai_future_top5_24h_confidence"] = future_top5_24h["confidence"]
        signal["ai_model_status"] = prediction["status"]
        signal["ai_training_samples"] = prediction["samples"]
        signal["ai_win_probability"] = prediction["probability"]
        signal["ai_bullish_probability_15m"] = prediction["probability"]
        signal["ai_confidence"] = prediction["confidence"]
        signal["ai_model_source"] = prediction["source"]
        signal["ai_neighbours"] = prediction.get("neighbours", 0)
        signal["ai_bullish_probability_30m"] = prediction_30m["probability"]
        signal["ai_bullish_probability_60m"] = prediction_60m["probability"]
        weighted = [(prediction["probability"], 0.5), (prediction_30m["probability"], 0.3), (prediction_60m["probability"], 0.2)]
        available = [(float(value), weight) for value, weight in weighted if value is not None]
        weight_total = sum(weight for _, weight in available)
        signal["ai_rank_score"] = round(sum(value * weight for value, weight in available) / weight_total, 4) if weight_total else None

def entry_quality_reasons(signal):
    """V22: strict multi-timeframe confirmation, anti-FOMO and strategy-specific volume gates."""
    reasons = []
    if signal.get("market_risk_off", False):
        reasons.append("BTC risk-off: tren 1H dan 15m sama-sama bearish")
    if signal.get("learning_blocked", False):
        reasons.append("Riwayat trade koin menunjukkan profit factor rendah dan expectancy negatif")
    if signal.get("ai_market_risk_blocked", False):
        reasons.append("AI mendeteksi pola pasar bearish dengan confidence memadai pada 15m dan 30m")
    if not signal.get("v17_entry_ready", False):
        reasons.append("Konfluensi 5m/15m/1H belum cukup kuat")
    if signal.get("trend_1h") == "BEARISH":
        reasons.append("Tren 1H masih bearish")
    if signal.get("trend_15m") == "BEARISH":
        reasons.append("Struktur 15m masih bearish")
    if not signal.get("trigger_5m_confirmed", False):
        reasons.append("Candle 5m belum mengonfirmasi entry")
    if float(signal.get("v17_score", 0)) < 70:
        reasons.append("Skor multi-timeframe di bawah 70")
    if float(signal.get("volume_ratio_15m", 0)) < 0.85:
        reasons.append("Volume 15m belum mendukung")
    if float(signal.get("return_15m_pct", 0)) > MAX_ENTRY_RET15_PCT:
        reasons.append("Harga terlalu jauh naik dalam 15 menit")
    if signal.get("trend_15m") != "BULLISH":
        reasons.append("Tren 15m belum bullish")
    if signal.get("trend_1h") == "BEARISH":
        reasons.append("Konfirmasi tren 1h belum aman")
    if float(signal.get("rsi_5m", 50)) > 72:
        reasons.append("RSI 5m terlalu panas; hindari mengejar candle")
    strategy = str(signal.get("strategy", "")).upper()
    rvol = float(signal.get("rvol", 0))
    if strategy == "MOMENTUM" and rvol < 1.5:
        reasons.append("RVOL momentum di bawah 1.5")
    if strategy in ("EARLY_REBOUND", "ACCUMULATION"):
        if not signal.get("rebound_confirmed", False):
            reasons.append("Rebound belum terkonfirmasi")
        if rvol < MIN_REBOUND_RVOL:
            reasons.append("RVOL rebound belum cukup")
    return list(dict.fromkeys(reasons))


def entry_quality_ok(signal):
    return not entry_quality_reasons(signal)


def v26_technical_entry_reasons(signal):
    """V31 balanced technical lane: BTC risk-off is a conditional filter, not a blanket veto."""
    reasons = []
    risk_off_recovery = v31_risk_off_recovery_eligible(signal)
    signal["v31_risk_off_recovery_eligible"] = risk_off_recovery
    if signal.get("market_risk_off", False) and not risk_off_recovery:
        reasons.append("BTC risk-off: momentum dan arus beli koin belum cukup kuat")
    if signal.get("learning_blocked", False):
        reasons.append("Riwayat metode teknikal koin masih lemah")
    if signal.get("ai_market_risk_blocked", False) and not risk_off_recovery:
        reasons.append("AI mendeteksi risiko bearish")
    trend5 = signal.get("trend_5m")
    trend15 = signal.get("trend_15m")
    trend1h = signal.get("trend_1h")
    if trend1h == "BEARISH" and trend15 == "BEARISH" and not risk_off_recovery:
        reasons.append("Tren 1H dan 15m sama-sama bearish")
    if trend5 == "BEARISH" and trend15 == "BEARISH":
        reasons.append("Momentum 5m dan 15m sama-sama bearish")
    if float(signal.get("v17_score", 0)) < 58:
        reasons.append("Skor momentum dasar di bawah 58")
    min_volume = 0.50 if risk_off_recovery else 0.65
    if float(signal.get("volume_ratio_15m", 0)) < min_volume:
        reasons.append("Volume 15m terlalu tipis")
    if float(signal.get("rsi_5m", 50)) > 78:
        reasons.append("RSI terlalu panas")
    if float(signal.get("rsi_5m", 50)) < 28:
        reasons.append("Risiko falling knife: RSI sangat rendah")
    if float(signal.get("return_15m_pct", 0)) > 2.5:
        reasons.append("Kenaikan 15m sudah terlalu jauh")
    if float(signal.get("return_1h_pct", 0)) > 8.0:
        reasons.append("Kenaikan 1H sudah terlalu jauh")
    if float(signal.get("change_24h_pct", 0)) > 35.0:
        reasons.append("Kenaikan 24H sudah terlalu jauh")
    if trend5 != "BULLISH" and not signal.get("trigger_5m_confirmed", False):
        reasons.append("Belum ada pemicu momentum 5m")
    return list(dict.fromkeys(reasons))


def v26_technical_entry_ok(signal):
    return not v26_technical_entry_reasons(signal)


def v24_whale_flow_score(
    buy_pressure_pct, buy_pressure_delta_pct, quote_acceleration, rvol,
    range_12_pct, close_location, price_above_ema9, ema9_rising,
):
    """Score early accumulation using public taker-flow/volume proxies, never wallet identity."""
    checks = [
        (buy_pressure_pct >= V24_MIN_BUY_PRESSURE, 20, "Taker-buy share dominan"),
        (buy_pressure_delta_pct >= V24_MIN_BUY_PRESSURE_DELTA, 16, "Tekanan beli meningkat"),
        (quote_acceleration >= V24_MIN_QUOTE_ACCELERATION, 20, "Akselerasi arus quote volume"),
        (rvol >= V24_MIN_RVOL, 6, "RVOL mendukung"),
        (range_12_pct <= 4.5, 8, "Harga masih relatif terkompresi"),
        (close_location >= 0.58, 10, "Penutupan candle dekat high"),
        (price_above_ema9, 8, "Harga bertahan di atas EMA9"),
        (ema9_rising, 12, "EMA9 mulai menanjak"),
    ]
    return min(sum(points for passed, points, _ in checks if passed), 100), [
        label for passed, _, label in checks if passed
    ]


def v31_risk_off_recovery_eligible(signal):
    """Balanced recovery exception: require aligned short-term demand, but not perfect flow."""
    if not signal.get("market_risk_off", False):
        return False
    taker = float(signal.get("buy_pressure_pct", 0))
    delta = float(signal.get("buy_pressure_change_pct", 0))
    accel = float(signal.get("v26_quote_acceleration_3x5m", signal.get("v24_quote_volume_acceleration_15m", 0)))
    flow_score = float(signal.get("v24_whale_flow_score", 0))
    rsi = float(signal.get("rsi_5m", 50))
    ret15 = float(signal.get("return_15m_pct", 0))
    return bool(
        flow_score >= 80 and taker >= 62 and delta >= 1.0 and accel >= 1.2
        and (signal.get("trend_5m") == "BULLISH" or signal.get("trigger_5m_confirmed", False))
        and not (signal.get("trend_5m") == "BEARISH" and signal.get("trend_15m") == "BEARISH")
        and 35 <= rsi <= 78
        and -0.8 <= ret15 <= 2.5
        and float(signal.get("volume_ratio_15m", 0)) >= 0.35
        and not signal.get("learning_blocked", False)
        and not signal.get("premover_learning_blocked", False)
    )


def v30_risk_off_premover_exception(signal):
    """Backward-compatible alias for existing V30 regression tests."""
    return v31_risk_off_recovery_eligible(signal)


def v24_pre_mover_entry_reasons(signal):
    """V31: flow-led entry with a balanced, evidence-based risk-off recovery exception."""
    reasons = []
    taker = float(signal.get("buy_pressure_pct", 0))
    delta = float(signal.get("buy_pressure_change_pct", 0))
    accel = float(signal.get("v26_quote_acceleration_3x5m", signal.get("v24_quote_volume_acceleration_15m", 0)))
    flow_score = float(signal.get("v24_whale_flow_score", 0))
    strong_flow = flow_score >= 85 and taker >= 65 and accel >= 1.5
    confirmed_flow = strong_flow or (flow_score >= 75 and taker >= 60 and accel >= 1.25)
    risk_off_exception = v31_risk_off_recovery_eligible(signal)
    signal["v31_risk_off_recovery_eligible"] = risk_off_exception
    signal["v30_risk_off_exception_eligible"] = risk_off_exception
    if not signal.get("v24_pre_mover_candidate", False) and not confirmed_flow:
        reasons.append("Belum ada kombinasi arus beli awal yang cukup")
    if flow_score < V24_MIN_WHALE_SCORE:
        reasons.append("Flow score di bawah ambang PRE-MOVER")
    # V43: flow must be demonstrably strengthening; high buy share alone is not enough.
    if not (taker >= V24_MIN_BUY_PRESSURE and delta >= V24_MIN_BUY_PRESSURE_DELTA and accel >= V24_MIN_QUOTE_ACCELERATION):
        reasons.append("Order flow belum meningkat: taker-buy, delta tekanan beli, dan akselerasi volume wajib lolos bersama")
    if signal.get("market_risk_off", False) and not risk_off_exception:
        reasons.append("BTC risk-off: belum memenuhi syarat recovery V31")
    if signal.get("premover_learning_blocked", False) or signal.get("learning_blocked", False):
        reasons.append("Riwayat PRE-MOVER koin menunjukkan expectancy negatif")
    if signal.get("trend_1h") == "BEARISH" and signal.get("trend_15m") == "BEARISH" and not risk_off_exception:
        reasons.append("Struktur 1H dan 15m sama-sama bearish")
    if signal.get("trend_15m") == "BEARISH" and signal.get("trend_5m") == "BEARISH":
        reasons.append("Momentum 5m dan 15m sama-sama bearish")
    if float(signal.get("rsi_5m", 50)) > 82:
        reasons.append("RSI terlalu panas; risiko mengejar lonjakan")
    if float(signal.get("rsi_5m", 50)) < 30:
        reasons.append("Risiko falling knife: RSI terlalu rendah")
    if float(signal.get("return_15m_pct", 0)) < -1.0 or float(signal.get("return_15m_pct", 0)) > 2.8:
        reasons.append("Gerak 15m terlalu lemah atau sudah terlalu jauh")
    if float(signal.get("return_1h_pct", 0)) > V24_MAX_RETURN_1H:
        reasons.append("Kenaikan 1H sudah melewati batas anti-kejar")
    if float(signal.get("change_24h_pct", 0)) > V24_MAX_CHANGE_24H:
        reasons.append("Kenaikan 24H sudah melewati batas anti-kejar")
    min_rvol = 0.20 if strong_flow else 0.35
    if float(signal.get("volume_ratio_15m", 0)) < min_rvol:
        reasons.append("Volume 15m terlalu tipis untuk mendukung arus beli")
    signal["v28_premover_tier"] = "PRE-MOVER RISK-OFF RECOVERY V31" if risk_off_exception else ("PRE-MOVER CONFIRMED" if confirmed_flow else "PRE-MOVER EARLY")
    signal["v28_ai_soft_penalty"] = 0.15 if signal.get("ai_market_risk_blocked", False) else 0.0
    return list(dict.fromkeys(reasons))


def v24_pre_mover_entry_ok(signal):
    return not v24_pre_mover_entry_reasons(signal)


def v42_premover_whale_assessment(signal):
    """V42 early radar based on public taker-flow/volume proxies, not whale identity."""
    def num(key, default=0.0):
        try: return float(signal.get(key, default) if signal.get(key) is not None else default)
        except (TypeError, ValueError): return default
    flow = num("v24_whale_flow_score")
    taker = num("buy_pressure_pct", 50)
    delta = num("buy_pressure_change_pct")
    accel = num("v26_quote_acceleration_3x5m", num("v24_quote_volume_acceleration_15m"))
    rvol = num("rvol", num("volume_ratio_15m"))
    accumulation = num("v26_accumulation_quality_score")
    ret15, change24 = num("return_15m_pct"), num("change_24h_pct")
    trend15, trend1h = signal.get("trend_15m") == "BULLISH", signal.get("trend_1h") == "BULLISH"
    compression = num("v26_compression_range_pct", num("range_12_candles_pct", 99))
    taker_score = max(0.0, min(100.0, 50 + (taker - 50) * 2.5))
    score = round(flow*.35 + taker_score*.20 + max(0,min(100,accel/2*100))*.20 + max(0,min(100,rvol/2*100))*.10 + (100 if trend15 and trend1h else 75 if trend15 else 25)*.10 + max(accumulation,max(0,min(100,(5-compression)/5*100)))*.05, 1)
    try: ranked = int(signal.get("mover_1h_rank") or 999) <= 10 or int(signal.get("mover_24h_rank") or 999) <= 20
    except (TypeError, ValueError): ranked = False
    whale = flow >= 85 and taker >= 60 and delta >= 1 and accel >= 1.5
    # V43: mandatory rising buy pressure before either mover ranking; no late entry.
    eligible = (not ranked and score >= 72 and flow >= 70 and taker >= 56 and delta >= 1.0 and accel >= 1.15 and -0.5 <= ret15 <= 2.8 and change24 <= 20 and (trend15 or signal.get("trigger_5m_confirmed", False)))
    reasons = [label for ok,label in [(flow>=70,"whale-flow kuat"),(taker>=56,"taker-buy dominan"),(delta>=1,"tekanan beli meningkat"),(accel>=1.15,"quote-volume berakselerasi"),(rvol>=1,"RVOL mendukung"),(trend15,"tren 15m bullish"),(trend1h,"tren 1H bullish"),(compression<=3,"harga masih terkompresi")] if ok]
    return {"score":score,"eligible":bool(eligible),"ranked_target_already":bool(ranked),"whale_alert":bool(whale),"whale_alert_level":"STRONG" if whale else ("WATCH" if flow>=70 and taker>=56 else "LOW"),"flow_score":flow,"buy_pressure_pct":taker,"buy_pressure_delta_pct":delta,"quote_acceleration":accel,"rvol":rvol,"return_15m_pct":ret15,"change_24h_pct":change24,"reasons":reasons,"data_note":"Whale-flow proxy dari taker trades/volume/order book publik; bukan identifikasi wallet whale."}
def v41_pre_mover_prediction(signal):
    """Require a forward estimate for entering Top 10 1H or Top 20 24H before rank membership."""
    try:
        rank_1h = int(signal.get("mover_1h_rank") or 999)
        rank_24h = int(signal.get("mover_24h_rank") or 999)
    except (TypeError, ValueError):
        rank_1h, rank_24h = 999, 999
    if rank_1h <= 10 or rank_24h <= 20:
        return {"eligible": False, "reason": "Sudah masuk target mover; anti-late-entry aktif", "target": None}
    p1 = signal.get("ai_future_top10_1h_probability")
    p24 = signal.get("ai_future_top20_24h_probability")
    n1 = int(signal.get("ai_future_top10_1h_samples") or 0)
    n24 = int(signal.get("ai_future_top20_24h_samples") or 0)
    try:
        p1 = float(p1) if p1 is not None else -1.0
    except (TypeError, ValueError):
        p1 = -1.0
    try:
        p24 = float(p24) if p24 is not None else -1.0
    except (TypeError, ValueError):
        p24 = -1.0
    hit1 = n1 >= V41_MIN_FORWARD_SAMPLES and p1 >= V41_MIN_TOP10_1H_PROBABILITY
    hit24 = n24 >= V41_MIN_FORWARD_SAMPLES and p24 >= V41_MIN_TOP20_24H_PROBABILITY
    if hit1 and hit24: return {"eligible": True, "reason": "Prediksi Top 10 1H + Top 20 24H sebelum ranking", "target": "BOTH", "probability": max(p1, p24), "mode": "LEARNED_FORWARD"}
    if hit1: return {"eligible": True, "reason": "Prediksi Top 10 1H sebelum ranking", "target": "TOP10_1H", "probability": p1, "mode": "LEARNED_FORWARD"}
    if hit24: return {"eligible": True, "reason": "Prediksi Top 20 24H sebelum ranking", "target": "TOP20_24H", "probability": p24, "mode": "LEARNED_FORWARD"}
    early = v42_premover_whale_assessment(signal)
    if early["eligible"]: return {"eligible": True, "reason": "V42 early radar: pre-mover + whale-flow kuat sebelum ranking; forward sample belum matang", "target": "EARLY_RADAR", "probability": None, "mode": "RULE_CONFIRMED_EARLY_RADAR", "radar_score": early["score"]}
    return {"eligible": False, "reason": "Prediksi forward belum lolos dan skor early pre-mover/whale-flow belum cukup", "target": None, "mode": "WAIT"}


def v41_orderflow_entry_ok(signal):
    """V43: every entry requires rising public taker-buy flow before mover rank membership."""
    try:
        buy_pressure = float(signal.get("buy_pressure_pct", 0) or 0)
        delta = float(signal.get("buy_pressure_change_pct", 0) or 0)
        acceleration = float(signal.get("v26_quote_acceleration_3x5m", signal.get("v24_quote_volume_acceleration_15m", 0)) or 0)
        flow_score = float(signal.get("v24_whale_flow_score", 0) or 0)
    except (TypeError, ValueError):
        return False
    # A wide quoted spread is a hard execution-quality veto even when taker flow is strong.
    spread_checked = bool(signal.get("v38_orderbook_checked", False))
    try:
        spread_pct = float(signal.get("v38_orderbook_spread_pct", 0) or 0)
    except (TypeError, ValueError):
        return False
    spread_ok = (not spread_checked) or spread_pct <= 0.10
    return (buy_pressure >= max(56.0, V24_MIN_BUY_PRESSURE)
            and delta >= max(1.0, V24_MIN_BUY_PRESSURE_DELTA)
            and acceleration >= max(1.15, V24_MIN_QUOTE_ACCELERATION)
            and flow_score >= 70.0
            and spread_ok)


def v41_entry_block_reasons(signal):
    """V41: buy only a predicted future mover while it is still outside both target ranks."""
    reasons = []
    if not V41_ENTRY_ENABLED:
        return ["V41 entry engine disabled"]
    prediction = v41_pre_mover_prediction(signal)
    signal["v41_pre_mover_prediction"] = prediction
    if not prediction["eligible"]:
        reasons.append(prediction["reason"])
    technical = v26_technical_entry_ok(signal)
    premover = v24_pre_mover_entry_ok(signal)
    if not premover:
        reasons.append("PRE-MOVER + WHALE FLOW wajib lolos; teknikal tidak boleh menjadi jalur entry mandiri")
    elif technical:
        signal["entry_path"] = "DUAL_CONFIRMATION"
    else:
        signal["entry_path"] = "PREMOVER_WHALE_FLOW"
    if float(signal.get("score", 0) or 0) < V41_MIN_ENTRY_SCORE:
        reasons.append(f"Skor sinyal di bawah ambang V41 {V41_MIN_ENTRY_SCORE:.0f}")
    if signal.get("trend_15m") != "BULLISH" and not v31_risk_off_recovery_eligible(signal):
        reasons.append("Tren 15m belum bullish dan bukan recovery terkonfirmasi")
    if signal.get("trend_1h") == "BEARISH" and not v31_risk_off_recovery_eligible(signal):
        reasons.append("Tren 1H bearish tanpa recovery terkonfirmasi")
    return list(dict.fromkeys(reasons))


def apply_market_regime_filter(signals):
    """Block fresh entries when BTC confirms a broad 1h + 15m bearish regime."""
    btc = next((item for item in signals if item.get("symbol") == "BTCUSDT"), None)
    risk_off = bool(btc and btc.get("trend_1h") == "BEARISH" and btc.get("trend_15m") == "BEARISH")
    for signal in signals:
        signal["market_risk_off"] = risk_off
    return risk_off


def apply_momentum_timeout(wallet, signals, rate, price_map):
    """V17: let positions breathe; exit early only on persistent multi-timeframe thesis failure."""
    by_symbol = {item.get("symbol"): item for item in signals}
    keep = []
    closed_symbols = set()
    for position in wallet.get("positions", []):
        signal = by_symbol.get(position.get("symbol"))
        price = price_map.get(
            position["symbol"],
            position.get("last_price_usdt", position.get("entry_price_usdt", 0)),
        )
        if not price or signal is None:
            keep.append(position)
            continue
        broken = (
            signal.get("trend_1h") == "BEARISH"
            and signal.get("trend_15m") == "BEARISH"
            and float(price) < float(signal.get("ema20_15m", 0) or 0)
            and float(signal.get("v17_score", 100)) < 35
        )
        position["structure_break_count"] = (
            int(position.get("structure_break_count", 0)) + 1 if broken else 0
        )
        if broken and position["structure_break_count"] >= 3:
            quantity = float(position.get("quantity", 0))
            entry_cost = float(position.get("entry_total_idr", 0))
            net_value = quantity * float(price) * rate * (1 - COST)
            net_pnl_pct = ((net_value / entry_cost) - 1) * 100 if entry_cost else 0.0
            # This is a structural invalidation, not a timer-based weak-momentum exit.
            if net_pnl_pct <= V22_STRUCTURE_EXIT_MIN_PNL_PCT:
                close_position(wallet, position, float(price), rate, "MTF_STRUCTURE_INVALIDATION")
                closed_symbols.add(position["symbol"])
                continue
        position["last_price_usdt"] = float(price)
        position["momentum_state"] = (
            "STRUKTUR RUSAK - KONFIRMASI"
            if broken else "TREND TERJAGA - HOLD"
        )
        keep.append(position)
    wallet["positions"] = keep
    return closed_symbols


def v33_daily_rollover(wallet):
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
    if wallet.get("v33_daily_date") != today:
        wallet["v33_daily_date"] = today
        wallet["v33_daily_entry_notional_idr"] = 0.0
        wallet["v33_daily_stop_triggered"] = False
        wallet["v33_daily_reset_at"] = now()


def v33_daily_metrics(wallet, price_map, rate):
    v33_daily_rollover(wallet)
    today = wallet.get("v33_daily_date")
    realized = sum(float(t.get("pnl_idr", 0)) for t in wallet.get("trades", [])
        if t.get("v33_trade") and str(t.get("closed_at", "")).startswith(today))
    unrealized = 0.0
    for p in wallet.get("positions", []):
        if p.get("v33_trade"):
            mark = float(price_map.get(p["symbol"], p.get("last_price_usdt", p["entry_price_usdt"])))
            unrealized += float(p["quantity"]) * mark * rate * (1 - COST) - float(p.get("entry_total_idr", 0))
    entry_total = float(wallet.get("v33_daily_entry_notional_idr", 0))
    capital_base = float(wallet.get("initial_cash_idr", 0))
    notional_limit = entry_total * V33_DAILY_ENTRY_LOSS_PCT
    capital_limit = capital_base * V36_DAILY_LOSS_CAP_PCT
    limit = min(notional_limit, capital_limit) if notional_limit > 0 else capital_limit
    pnl = realized + unrealized
    return {"pnl_idr": round(pnl, 2), "realized_pnl_idr": round(realized, 2),
        "unrealized_pnl_idr": round(unrealized, 2), "entry_notional_idr": round(entry_total, 2),
        "loss_limit_idr": round(limit, 2),
        "loss_used_pct": round(abs(min(0.0, pnl)) / limit * 100, 2) if limit else 0.0}


def enforce_v33_daily_stop(wallet, price_map, rate):
    m = v33_daily_metrics(wallet, price_map, rate)
    if m["loss_limit_idr"] > 0 and m["pnl_idr"] <= -m["loss_limit_idr"]:
        live = prices([p["symbol"] for p in wallet.get("positions", []) if p.get("v33_trade")])
        keep = []
        for p in wallet.get("positions", []):
            if not p.get("v33_trade"):
                keep.append(p)
                continue
            px = live.get(p["symbol"], price_map.get(p["symbol"]))
            if px:
                close_position(wallet, p, px, rate, "V33_DAILY_RISK_CIRCUIT_BREAKER")
            else:
                keep.append(p)
        wallet["positions"] = keep
        wallet["v33_daily_stop_triggered"] = True
    return m


def v36_is_top10_1h_mover(signal):
    try:
        rank = int((signal or {}).get("mover_1h_rank", 999) or 999)
    except (TypeError, ValueError):
        return False
    return 1 <= rank <= 10


def v36_entry_assessment(coin_stats, method_stats):
    """Classify proven positive expectancy versus small-sample learning or mature weak history."""
    coin_stats = coin_stats or {}
    method_stats = method_stats or {}
    coin_n = int(coin_stats.get("closed_trades", 0) or 0)
    method_n = int(method_stats.get("closed_trades", 0) or 0)
    wr = float(coin_stats.get("win_rate_pct", 0) or 0)
    pf_raw = coin_stats.get("profit_factor")
    pf = float("inf") if pf_raw == "inf" else (float(pf_raw) if pf_raw is not None else 0.0)
    exp = float(coin_stats.get("expectancy_pct", coin_stats.get("avg_pnl_pct", 0)) or 0)
    mwr = float(method_stats.get("win_rate_pct", 0) or 0)
    mpf_raw = method_stats.get("profit_factor")
    mpf = float("inf") if mpf_raw == "inf" else (float(mpf_raw) if mpf_raw is not None else 0.0)
    mexp = float(method_stats.get("expectancy_pct", method_stats.get("avg_pnl_pct", 0)) or 0)
    coin_proven = (
        wr >= V36_MIN_WIN_RATE_PCT and pf >= V36_MIN_PROFIT_FACTOR
        and exp >= V36_MIN_EXPECTANCY_PCT
    )
    if coin_n >= V36_MIN_COIN_SAMPLES and not coin_proven:
        return {"tier":"BLOCKED","entry_idr":0,
            "reason":"Riwayat koin sudah cukup tetapi WR/PF/expectancy koin belum memenuhi standar; entry ditolak.",
            "coin_wr":wr,"coin_samples":coin_n,"coin_pf":pf_raw,"coin_expectancy":exp,
            "method_wr":mwr if method_n else None,"method_samples":method_n}
    if coin_n < V36_MIN_COIN_SAMPLES or method_n < V36_MIN_METHOD_SAMPLES:
        return {"tier":"LEARNING","entry_idr":V36_LEARNING_ENTRY_IDR,
            "reason":f"Riwayat belum cukup: koin {coin_n}/{V36_MIN_COIN_SAMPLES}, metode {method_n}/{V36_MIN_METHOD_SAMPLES}.",
            "coin_wr":wr if coin_n else None,"coin_samples":coin_n,"coin_pf":pf_raw,
            "coin_expectancy":exp,"method_wr":mwr if method_n else None,"method_samples":method_n}
    method_proven = (
        mwr >= V36_MIN_WIN_RATE_PCT and mpf >= V36_MIN_PROFIT_FACTOR
        and mexp >= V36_MIN_EXPECTANCY_PCT
    )
    proven = coin_proven and method_proven
    if proven:
        return {"tier":"PROVEN","entry_idr":V36_BIG_ENTRY_IDR,
            "reason":"Statistik koin dan metode memenuhi ambang WR, PF, expectancy, dan jumlah sampel.",
            "coin_wr":wr,"coin_samples":coin_n,"coin_pf":pf_raw,"coin_expectancy":exp,
            "method_wr":mwr,"method_samples":method_n}
    return {"tier":"BLOCKED","entry_idr":0,
        "reason":"Riwayat sudah cukup tetapi WR/PF/expectancy belum memenuhi standar entry besar; tidak dinaikkan ke entry pembelajaran.",
        "coin_wr":wr,"coin_samples":coin_n,"coin_pf":pf_raw,"coin_expectancy":exp,
        "method_wr":mwr,"method_samples":method_n}


def v43_swing_entry_eligible(signal):
    """Top-3 24h swing lane: liquid pullback followed by a confirmed rebound."""
    try:
        rank = int(signal.get("mover_24h_rank") or 999)
        rank1 = int(signal.get("mover_1h_rank") or 999)
        volume = float(signal.get("quote_volume_24h_usdt", signal.get("quote_volume", 0)) or 0)
        pullback = abs(float(signal.get("distance_from_24h_high_pct", 0) or 0))
        rvol = float(signal.get("rvol", 0) or 0)
        rebound = float(signal.get("rebound_score", 0) or 0)
        ret15 = float(signal.get("return_15m_pct", 0) or 0)
        rsi = float(signal.get("rsi_5m", 50) or 50)
        ai_prob = max(float(signal.get("ai_future_top5_24h_probability") or 0),
                      float(signal.get("ai_gain24h_probability_15m") or 0))
        ai_samples = max(int(signal.get("ai_future_top5_24h_samples") or 0),
                         int(signal.get("ai_gain24h_samples") or 0))
    except (TypeError, ValueError):
        return False
    signal["v43_swing_ai_probability"] = round(ai_prob, 4)
    signal["v43_swing_ai_samples"] = ai_samples
    signal["v43_swing_setup_score"] = round(rebound * 0.65 + ai_prob * 100 * 0.35, 2)
    # Swing radar covers the union of Top 20 gainers 24H and the #1 gainer 1H.
    # Current rank membership is an intended candidate source, not a late-entry veto.
    in_swing_universe = (rank <= 20) or (rank1 <= 1)
    return bool(
        in_swing_universe
        and volume >= float(os.getenv("SWING_MIN_24H_QUOTE_VOLUME", "1500000"))
        and 0.3 <= pullback <= float(os.getenv("SWING_MAX_PULLBACK_FROM_HIGH_PCT", "10.0"))
        and (signal.get("rebound_confirmed") or (
            signal.get("rsi_rising") and (signal.get("reclaim_ema9") or signal.get("higher_lows"))
            and rebound >= 50
        ))
        and rvol >= float(os.getenv("SWING_MIN_RVOL", "0.65"))
        and -1.2 <= ret15 <= 3.0 and rsi < 80
        and (ai_prob >= 0.05 or rebound >= 55)
    )


def v43_early_entry_eligible(signal):
    """Technical, early flow, or forward model can qualify independently; avoid late chasing."""
    try:
        rank1 = int(signal.get("mover_1h_rank") or 999)
        rank24 = int(signal.get("mover_24h_rank") or 999)
        ret15 = float(signal.get("return_15m_pct", 0) or 0)
        ret1h = float(signal.get("return_1h_pct", 0) or 0)
        change24 = float(signal.get("change_24h_pct", 0) or 0)
        score = float(signal.get("score", 0) or 0)
        v17 = float(signal.get("v17_score", 0) or 0)
        rvol = float(signal.get("rvol", 0) or 0)
        flow = float(signal.get("v24_whale_flow_score", 0) or 0)
        taker = float(signal.get("buy_pressure_pct", 50) or 50)
        delta = float(signal.get("buy_pressure_change_pct", 0) or 0)
        accel = float(signal.get("v26_quote_acceleration_3x5m", signal.get("v24_quote_volume_acceleration_15m", 0)) or 0)
        rsi = float(signal.get("rsi_5m", 50) or 50)
    except (TypeError, ValueError):
        return False
    # Top-1 1h and Top-3 24h are not chased; Top-3 24h uses the separate swing lane.
    if rank1 <= 1 or rank24 <= 3:
        return False
    if ret15 > 3.5 or ret1h > 8.0 or change24 > 40 or rsi < 27 or rsi > 80:
        return False
    quality = max(score, v17)
    technical = (
        (signal.get("trend_5m") == "BULLISH" or signal.get("trigger_5m_confirmed"))
        and (signal.get("trend_15m") == "BULLISH" or signal.get("rebound_confirmed"))
        and rvol >= 0.30 and rsi >= 30 and quality >= 50
    )
    flow = (
        (flow >= 45 or taker >= 50.5 or delta >= 0.2 or accel >= 0.85)
        and (signal.get("trend_15m") == "BULLISH" or signal.get("trigger_5m_confirmed")
             or signal.get("rebound_confirmed"))
        and quality >= 48
    )
    model = (
        max(float(signal.get("ai_future_top10_1h_probability") or 0),
            float(signal.get("ai_future_top20_24h_probability") or 0)) >= 0.05
        and quality >= 50
    )
    premover = bool(signal.get("v24_pre_mover_candidate")) and quality >= 48
    return bool(technical or flow or model or premover)


def v43_entry_lane(signal):
    if v43_swing_entry_eligible(signal):
        return "SWING_PULLBACK_REBOUND"
    if v43_early_entry_eligible(signal):
        technical = (
            (signal.get("trend_5m") == "BULLISH" or signal.get("trigger_5m_confirmed"))
            and (signal.get("trend_15m") == "BULLISH" or signal.get("rebound_confirmed"))
        )
        flow = (
            float(signal.get("v24_whale_flow_score", 0) or 0) >= 45
            or float(signal.get("buy_pressure_pct", 0) or 0) >= 50.5
            or float(signal.get("buy_pressure_change_pct", 0) or 0) >= 0.2
            or float(signal.get("v26_quote_acceleration_3x5m", 0) or 0) >= 0.85
        )
        return "DUAL_CONFIRMATION" if technical and flow else ("TECHNICAL" if technical else "PREMOVER_WHALE_FLOW")
    return None


def open_positions(wallet, signals, rate, price_map, closed_symbols):
    v33_daily_rollover(wallet)
    if wallet.get("v33_daily_stop_triggered"):
        print("[V33 RISK STOP] Entries disabled for this WIB day.")
        return
    if not V41_ENTRY_ENABLED:
        wallet["v41_entry_status"] = "PAUSED_FOR_STRATEGY_AUDIT"
        wallet["v41_entry_blocked_at"] = now()
        print("[V41 CAPITAL PROTECTION] New entries paused; existing positions continue through Takeshi risk management.")
        return
    opened = {position["symbol"] for position in wallet["positions"]}
    stats_by_symbol = learning_report(wallet).get("symbol_performance", {})
    # V43: independent technical / early-flow / learned pre-mover / swing entry lanes.
    candidates = []
    for signal in signals:
        lane = v43_entry_lane(signal)
        if not lane:
            continue
        if signal.get("symbol") in opened or signal.get("symbol") in closed_symbols:
            continue
        if recent_stop_cooldown(wallet, signal.get("symbol")):
            continue
        if signal.get("learning_blocked", False) and lane != "SWING_PULLBACK_REBOUND":
            continue
        signal["v43_entry_lane"] = lane
        candidates.append(signal)
    candidates.sort(key=lambda item: (
        item.get("v43_entry_lane") == "SWING_PULLBACK_REBOUND",
        float(item.get("v43_swing_setup_score", item.get("score", 0)) or 0),
        float(item.get("v24_whale_flow_score", 0) or 0),
        float(item.get("rvol", 0) or 0),
        float(item.get("quote_volume_24h_usdt", 0) or 0),
    ), reverse=True)
    for index, signal in enumerate(candidates):
        if len(wallet["positions"]) >= MAX_POS:
            print(f"[SKIP BUY] position cap reached ({MAX_POS})")
            break
        symbol = signal["symbol"]
        available_cash = max(0.0, float(wallet.get("cash_idr", 0)))
        capital_base = float(wallet.get("initial_cash_idr", 0))
        score = float(signal.get("score", 0))
        flow_score = float(signal.get("v24_whale_flow_score", 0))
        ai_probability = max(
            float(signal.get("ai_premover_probability_15m") or 0),
            float(signal.get("ai_technical_probability_15m") or 0),
        )
        high_quality = (
            score >= 90 and flow_score >= 85 and ai_probability >= 0.62
            and signal.get("trend_15m") == "BULLISH"
            and signal.get("trend_1h") == "BULLISH"
        )
        strong_quality = (
            score >= 85 and flow_score >= 75 and ai_probability >= 0.55
            and signal.get("trend_15m") == "BULLISH"
        )
        risk_off_entry = bool(signal.get("v31_risk_off_recovery_eligible", False) or (signal.get("market_risk_off", False) and v31_risk_off_recovery_eligible(signal)))
        technical_ok = v26_technical_entry_ok(signal)
        premover_ok = v24_pre_mover_entry_ok(signal)
        entry_path = signal.get("v43_entry_lane") or ("DUAL_CONFIRMATION" if technical_ok and premover_ok else ("TECHNICAL" if technical_ok else "PREMOVER_WHALE_FLOW"))
        is_swing = entry_path == "SWING_PULLBACK_REBOUND"
        stop_pct = float(os.getenv("SWING_STOP_LOSS_PCT", "2.5")) / 100 if is_swing else V34_FIXED_SL_PCT
        take_profit_pct = float(os.getenv("SWING_TAKE_PROFIT_PCT", "8.0")) / 100 if is_swing else V34_FIXED_SL_PCT * V34_FIXED_TP_R_MULTIPLE
        coin_stats = stats_by_symbol.get(symbol, {})
        method_stats = (coin_stats.get("strategy_performance", {}) or {}).get(entry_path, {})
        tier = v36_entry_assessment(coin_stats, method_stats)
        # Historical weakness affects sizing preference, not an absolute entry veto.
        remaining_slots = max(1, min(MAX_POS - len(wallet["positions"]), len(candidates) - index))
        deployable_cash = max(0.0, float(wallet.get("cash_idr", 0)) - CASH_RESERVE_IDR)
        # Divide all deployable cash across qualified candidates, rather than
        # capping every buy at the old Rp100k learning slot.
        slot_budget = deployable_cash / remaining_slots
        if deployable_cash <= 0 or slot_budget <= 0:
            print(f"[CASH RESERVE] Rp{CASH_RESERVE_IDR:,.0f} minimum cash reserve reached.")
            break
        open_risk = sum(float(p.get("risk_amount_idr", float(p.get("entry_total_idr", 0)) * V34_FIXED_SL_PCT) or 0) for p in wallet["positions"])
        requested_risk = min(available_cash, slot_budget) * stop_pct
        if open_risk + requested_risk > capital_base * V36_PORTFOLIO_RISK_CAP_PCT:
            print(f"[SKIP BUY] {symbol}: portfolio stop-risk budget reached")
            continue
        deployed = sum(float(p.get("entry_total_idr", 0)) for p in wallet["positions"])
        deployment_room = max(0.0, capital_base * MAX_DEPLOYMENT_PCT - deployed)
        risk_off_deployed = sum(
            float(p.get("entry_total_idr", 0)) for p in wallet["positions"]
            if p.get("risk_off_entry", False)
        )
        # Remove the old 12% risk-off exposure ceiling; portfolio stop-risk still protects capital.
        risk_off_room = deployment_room
        allocation = min(max(0.0, available_cash - CASH_RESERVE_IDR), slot_budget, deployment_room, risk_off_room)
        if FIXED_ENTRY_ALLOCATION_IDR > 0:
            allocation = min(allocation, FIXED_ENTRY_ALLOCATION_IDR)
        if allocation < 10000:
            print(f"[SKIP BUY] {symbol}: allocation too small after Rp{CASH_RESERVE_IDR:,.0f} cash reserve.")
            continue

        market_price = float(signal["price_usdt"])
        market_price_idr = float(signal["price_idr"])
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
            "stop_loss_usdt": fill_price * (1 - stop_pct),
            "active_stop_loss_usdt": fill_price * (1 - stop_pct),
            "take_profit_usdt": fill_price * (1 + take_profit_pct),
            "v33_trade": True,
            "v34_trade": True,
            "v36_trade": True,
            "v38_trade": True,
            "v38_entry_mover_1h_rank": signal.get("mover_1h_rank"),
            "v38_entry_mover_24h_rank": signal.get("mover_24h_rank"),
            "v38_entry_orderbook_confirmed": bool(signal.get("v38_orderbook_confirmed")),
            "v36_entry_tier": tier["tier"] if tier["tier"] != "BLOCKED" else "LEARNING_OVERRIDE",
            "v36_entry_tier_reason": tier["reason"] + " | V43: soft sizing preference, not a hard entry block.",
            "v36_entry_mover_1h_rank": int(signal.get("mover_1h_rank") or 999),
            "v36_entry_top10_1h_appearances": int(signal.get("top10_1h_appearances", 0) or 0),
            "v36_entry_coin_win_rate_pct": tier.get("coin_wr"),
            "v36_entry_coin_samples": tier.get("coin_samples", 0),
            "v36_entry_coin_profit_factor": tier.get("coin_pf"),
            "v36_entry_coin_expectancy_pct": tier.get("coin_expectancy"),
            "v36_entry_method_win_rate_pct": tier.get("method_wr"),
            "v36_entry_method_samples": tier.get("method_samples", 0),
            "risk_amount_idr": round(debit * stop_pct, 2),
            "risk_reward_ratio": round(take_profit_pct / stop_pct, 3) if stop_pct else V34_FIXED_TP_R_MULTIPLE,
            "strategy_horizon": "SWING" if is_swing else "INTRADAY",
            "swing_ai_probability": signal.get("v43_swing_ai_probability") if is_swing else None,
            "swing_ai_samples": signal.get("v43_swing_ai_samples") if is_swing else None,
            "peak_price_usdt": market_price,
            "trailing_active": False,
            "opened_at": now(),
            "signal_score": signal["score"],
            "entry_features": learning_features(signal),
            "momentum_score": signal["momentum_score"],
            "rebound_score": signal["rebound_score"],
            "strategy": entry_path + "_" + signal["strategy"],
            "entry_path": entry_path,
            "risk_off_entry": risk_off_entry,
            "entry_ai_probability_15m": max(
                float(signal.get("ai_premover_probability_15m") or 0),
                float(signal.get("ai_technical_probability_15m") or 0),
            ) if entry_path == "DUAL_CONFIRMATION" else (
                signal.get("ai_premover_probability_15m") if entry_path == "PREMOVER_WHALE_FLOW"
                else signal.get("ai_technical_probability_15m")
            ),
            "entry_ai_samples": max(
                int(signal.get("ai_premover_samples") or 0),
                int(signal.get("ai_technical_samples") or 0),
            ) if entry_path == "DUAL_CONFIRMATION" else (
                signal.get("ai_premover_samples") if entry_path == "PREMOVER_WHALE_FLOW"
                else signal.get("ai_technical_samples")
            ),
            "v24_whale_flow_score": signal.get("v24_whale_flow_score"),
            "v17_score": signal.get("v17_score"),
            "entry_trend_15m": signal.get("trend_15m"),
            "entry_trend_1h": signal.get("trend_1h"),
            "capital_cohort": "TAKESHI_V42",
            "v42_premover_whale_score": v42_premover_whale_assessment(signal)["score"],
            "v42_whale_alert_level": v42_premover_whale_assessment(signal)["whale_alert_level"],
            "last_price_usdt": market_price,
            "momentum_state": "STRONG",
            "last_momentum_strong_at": now(),
            "momentum_weak_since": None,
            "negative_since": None,
        })
        wallet["v33_daily_entry_notional_idr"] = float(wallet.get("v33_daily_entry_notional_idr", 0)) + debit
        opened.add(symbol)
        price_map[symbol] = market_price
        assessment = v42_premover_whale_assessment(signal)
        prediction = signal.get("v41_pre_mover_prediction") or {}
        def fmt(value):
            return "data belum tersedia" if value is None else f"{float(value):.2f}%"
        narrative = (
            f"TAKESHI ENTRY — {symbol} | {prediction.get('target', 'EARLY_RADAR')}. "
            f"Radar {assessment['score']:.1f}/100; whale-flow {assessment['flow_score']:.1f}/100 "
            f"({assessment['whale_alert_level']}); taker-buy {assessment['buy_pressure_pct']:.1f}%; "
            f"delta tekanan beli {assessment['buy_pressure_delta_pct']:.2f}; "
            f"akselerasi volume {assessment['quote_acceleration']:.2f}x; RVOL {assessment['rvol']:.2f}x; "
            f"return 15m {assessment['return_15m_pct']:.2f}%; perubahan 24h {assessment['change_24h_pct']:.2f}%. "
            f"Prediksi Top10 1H {fmt(signal.get('ai_future_top10_1h_probability'))}; "
            f"Top20 24H {fmt(signal.get('ai_future_top20_24h_probability'))}. "
            f"Entry Rp{debit:,.0f} pada {fill_price:.10g} USDT; "
            f"SL {fill_price*(1-stop_pct):.10g}; TP {fill_price*(1+take_profit_pct):.10g}. "
            f"Alasan: {', '.join(assessment['reasons']) or 'konfirmasi teknikal dan flow'}. "
            "Whale alert adalah proxy transaksi/order book publik, bukan identitas wallet whale."
        )
        takeshi_journal_add(wallet, {"type":"ENTRY","timestamp":now(),"symbol":symbol,
            "message":narrative,"capital_cohort":"TAKESHI_V42","radar_score":assessment["score"],
            "whale_alert_level":assessment["whale_alert_level"],"entry_idr":round(debit,2)})
        print(
            f"[BUY PAPER] {symbol} strategy={signal['strategy']} "
            f"score={signal['score']} rvol={signal.get('rvol')} allocation={debit:.0f} IDR"
        )


def main():
    DATA.mkdir(exist_ok=True)
    rate = fx_rate()
    print(f"[INFO] USD/IDR {rate:.2f}")

    existing = load(WALLET, None)
    # V12 reset: remove old paper positions, trades and learning history.
    fresh_wallet = not isinstance(existing, dict)
    if fresh_wallet:
        wallet = default_wallet(rate)
        save(LEARNING, {})
        print(
            f"[RESET V16] Fresh paper wallet: "
            f"${INITIAL_CASH_USD:.2f} = Rp{wallet['initial_cash_idr']:,.0f}; "
            "old positions, trades and learning history cleared."
        )
    else:
        wallet = existing
        wallet.setdefault("positions", [])
        wallet.setdefault("trades", [])
        wallet.setdefault("equity_history", [])
        wallet.setdefault("cash_idr", wallet.get("initial_cash_idr", 0))
        wallet.setdefault("v33_daily_entry_notional_idr", 0.0)
        print("[INFO] Upgrade: preserve wallet history and AI learning.")

    # V44: clear the stale daily circuit-breaker exactly once; preserve wallet history.
    v44_reset_ids = wallet.setdefault("v44_entry_reset_ids", [])
    if V44_ENTRY_RESET_ID and V44_ENTRY_RESET_ID not in v44_reset_ids:
        wallet["v33_daily_stop_triggered"] = False
        wallet["v33_daily_date"] = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
        wallet["v33_daily_entry_notional_idr"] = 0.0
        v44_reset_ids.append(V44_ENTRY_RESET_ID)
        wallet["v44_entry_reset_at"] = now()
        print("[V44 ENTRY RESET] Stale daily stop cleared once; wallet history and cash preserved.")

    # V32 one-time paper-capital contribution. Add to cash and cost basis without
    # closing positions, clearing trades, or resetting AI learning/history.
    v32_operation_id = os.getenv("V32_OPERATION_ID", "").strip()
    v32_topup_idr = float(os.getenv("V32_CAPITAL_TOPUP_IDR", "0"))
    applied_adjustments = wallet.setdefault("capital_adjustment_ids", [])
    if v32_operation_id and v32_operation_id not in applied_adjustments:
        if v32_topup_idr <= 0:
            raise RuntimeError("V32 capital top-up must be greater than zero.")
        wallet["cash_idr"] = float(wallet.get("cash_idr", 0)) + v32_topup_idr
        wallet["initial_cash_idr"] = float(wallet.get("initial_cash_idr", 0)) + v32_topup_idr
        wallet["initial_cash_usd"] = float(wallet.get("initial_cash_usd", INITIAL_CASH_USD)) + v32_topup_idr / rate
        wallet.setdefault("capital_contributions", []).append({
            "operation_id": v32_operation_id,
            "amount_idr": round(v32_topup_idr, 2),
            "timestamp": now(),
            "reason": "V32 paper capital contribution; historical PnL basis adjusted transparently",
        })
        applied_adjustments.append(v32_operation_id)
        wallet["capital_adjustment_ids"] = applied_adjustments[-100:]
        print(f"[V32 CAPITAL] Added Rp{v32_topup_idr:,.0f}; existing positions and history preserved.")

    v33_transition_id = "V33_TRANSITION_CLOSE_RESET_20261228"
    if not fresh_wallet and not wallet.get("v33_transition_id"):
        legacy = list(wallet.get("positions", []))
        live = prices([p["symbol"] for p in legacy]) if legacy else {}
        missing = [p["symbol"] for p in legacy if p["symbol"] not in live]
        if missing:
            raise RuntimeError("V33 transition aborted; live prices unavailable: " + ", ".join(missing))
        for p in legacy:
            close_position(wallet, p, live[p["symbol"]], rate, "V33_TRANSITION_CLOSE_V32")
        wallet["positions"] = []
        wallet["v33_transition_id"] = v33_transition_id
        wallet["v33_started_at"] = now()
        wallet["v33_daily_date"] = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
        wallet["v33_daily_entry_notional_idr"] = 0.0
        wallet["v33_daily_stop_triggered"] = False
        wallet["v33_daily_reset_at"] = now()
        print(f"[V33 TRANSITION] closed={len(legacy)}; V33 daily PnL reset; historical total retained.")
    elif fresh_wallet:
        wallet["v33_transition_id"] = v33_transition_id
        wallet["v33_started_at"] = now()
        wallet["v33_daily_date"] = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
        wallet["v33_daily_entry_notional_idr"] = 0.0
        wallet["v33_daily_stop_triggered"] = False
    v34_skip_entries = False
    v34_operation_id = os.getenv("V34_OPERATION_ID", "V34_TOPUP_1T_CLOSE_ALL_20261228").strip()
    v34_topup_idr = float(os.getenv("V34_CAPITAL_TOPUP_IDR", "1000000000000"))
    if not fresh_wallet and wallet.get("v34_transition_id") != v34_operation_id:
        current_positions = list(wallet.get("positions", []))
        live = prices([p["symbol"] for p in current_positions]) if current_positions else {}
        for p in current_positions:
            symbol = p["symbol"]
            mark = live.get(symbol)
            source = "BINANCE_LIVE"
            if not mark:
                mark = p.get("last_price_usdt") or p.get("market_entry_price_usdt") or p.get("entry_price_usdt")
                source = "LAST_KNOWN_PAPER_MARK"
            if not mark:
                raise RuntimeError("V34 transition cannot value position: " + symbol)
            close_position(wallet, p, float(mark), rate, "V34_TRANSITION_CLOSE_ALL_V33")
            wallet["trades"][-1]["exit_price_source"] = source
        wallet["positions"] = []
        if v34_topup_idr > 0:
            wallet["cash_idr"] = float(wallet.get("cash_idr", 0)) + v34_topup_idr
            wallet["initial_cash_idr"] = float(wallet.get("initial_cash_idr", 0)) + v34_topup_idr
            wallet["initial_cash_usd"] = float(wallet.get("initial_cash_usd", INITIAL_CASH_USD)) + v34_topup_idr / rate
            wallet.setdefault("capital_contributions", []).append({
                "operation_id": v34_operation_id, "amount_idr": round(v34_topup_idr, 2),
                "timestamp": now(), "reason": "V34 paper capital contribution; V33 positions closed at live paper marks",
            })
        wallet["capital_adjustment_ids"] = (wallet.get("capital_adjustment_ids", []) + [v34_operation_id])[-100:]
        wallet["v34_transition_id"] = v34_operation_id
        wallet["v34_started_at"] = now()
        wallet["v34_closed_positions_count"] = len(current_positions)
        wallet["v33_daily_entry_notional_idr"] = 0.0
        wallet["v33_daily_stop_triggered"] = False
        wallet["v33_daily_date"] = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
        v34_skip_entries = True
        print(f"[V34 TRANSITION] closed={len(current_positions)}; topup=Rp{v34_topup_idr:,.0f}; first scan entries paused.")
    # V36 one-time paper capital contribution. Existing positions and trade history remain intact.
    applied_v36 = wallet.setdefault("capital_adjustment_ids", [])
    if V36_OPERATION_ID and V36_OPERATION_ID not in applied_v36:
        if V36_CAPITAL_TOPUP_IDR <= 0:
            raise RuntimeError("V36 capital top-up must be greater than zero.")
        wallet["cash_idr"] = float(wallet.get("cash_idr", 0)) + V36_CAPITAL_TOPUP_IDR
        wallet["initial_cash_idr"] = float(wallet.get("initial_cash_idr", 0)) + V36_CAPITAL_TOPUP_IDR
        wallet["initial_cash_usd"] = float(wallet.get("initial_cash_usd", INITIAL_CASH_USD)) + V36_CAPITAL_TOPUP_IDR / rate
        wallet.setdefault("capital_contributions", []).append({
            "operation_id": V36_OPERATION_ID, "amount_idr": round(V36_CAPITAL_TOPUP_IDR, 2),
            "timestamp": now(), "reason": "V36 one-time paper capital contribution; all existing positions and trade history preserved",
        })
        applied_v36.append(V36_OPERATION_ID)
        wallet["capital_adjustment_ids"] = applied_v36[-100:]
        wallet["v36_capital_topup_idr"] = round(V36_CAPITAL_TOPUP_IDR, 2)
        print(f"[V36 CAPITAL] Added Rp{V36_CAPITAL_TOPUP_IDR:,.0f} once; existing positions/history preserved.")
    # V42 one-time clean paper-capital reset; legacy trades remain archived for audit.
    v42_reset_id = os.getenv("V42_RESET_OPERATION_ID", "TAKESHI_V42_RESET_1M_20261229").strip()
    v42_reset_amount = float(os.getenv("V42_RESET_CAPITAL_IDR", "1000000"))
    v42_skip_entries = False
    applied_v42 = wallet.setdefault("capital_adjustment_ids", [])
    if v42_reset_id and v42_reset_id not in applied_v42:
        if v42_reset_amount <= 0: raise RuntimeError("V42 reset capital must be greater than zero.")
        legacy_positions = list(wallet.get("positions", []))
        wallet["legacy_open_positions_archive"] = {"archived_at": now(), "reason": "V42 capital reset; not booked as realized PnL", "positions": legacy_positions}
        for old_trade in wallet.get("trades", []): old_trade.setdefault("capital_cohort", "LEGACY_PRE_TAKESHI_V42")
        wallet["positions"] = []
        wallet["cash_idr"] = round(v42_reset_amount, 2)
        wallet["initial_cash_idr"] = round(v42_reset_amount, 2)
        wallet["initial_cash_usd"] = round(v42_reset_amount / rate, 8)
        wallet["initial_usd_idr"] = round(rate, 2)
        wallet["active_capital_cohort"] = "TAKESHI_V42"
        wallet["v42_reset_at"] = now()
        wallet["v42_reset_capital_idr"] = round(v42_reset_amount, 2)
        wallet["v42_legacy_trade_count"] = len(wallet.get("trades", []))
        wallet["v42_legacy_open_positions_count"] = len(legacy_positions)
        wallet["v42_radar_observations"] = []
        wallet["takeshi_journal"] = [{"type": "SYSTEM", "timestamp": now(), "symbol": None, "capital_cohort": "TAKESHI_V42", "message": f"TAKESHI V42 AKTIF. Modal paper direset ke Rp{v42_reset_amount:,.0f}. {len(legacy_positions)} posisi lama diarsipkan tanpa dibukukan sebagai PnL; {len(wallet.get('trades', []))} trade lama dipertahankan sebagai data legacy dan dipisahkan dari statistik modal baru."}]
        applied_v42.append(v42_reset_id)
        wallet["capital_adjustment_ids"] = applied_v42[-100:]
        wallet["v33_daily_entry_notional_idr"] = 0.0
        wallet["v33_daily_stop_triggered"] = False
        wallet["v33_daily_date"] = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
        v42_skip_entries = True
        print(f"[V42 RESET] capital=Rp{v42_reset_amount:,.0f}; archived_positions={len(legacy_positions)}; legacy_trades={len(wallet.get('trades', []))}; first scan entries paused.")
    wallet["agent_version"] = "44.0"
    v33_daily_rollover(wallet)
    v29_skip_entries = False
    if fresh_wallet:
        price_map, closed_symbols = {}, set()
    elif v34_skip_entries or v42_skip_entries:
        price_map, closed_symbols = {}, set()
    else:
        operation_id = os.getenv("V29_OPERATION_ID", "").strip()
        topup_idr = float(os.getenv("V29_CAPITAL_TOPUP_IDR", "0"))
        applied = wallet.setdefault("capital_adjustment_ids", [])
        if operation_id and operation_id not in applied:
            current_positions = list(wallet.get("positions", []))
            live_prices = prices([p["symbol"] for p in current_positions])
            missing_prices = [p["symbol"] for p in current_positions if p["symbol"] not in live_prices]
            if missing_prices:
                raise RuntimeError(
                    "V29 reset aborted: live price unavailable for " + ", ".join(missing_prices)
                )
            for position in current_positions:
                close_position(
                    wallet, position, live_prices[position["symbol"]], rate,
                    "V29_MANUAL_STRATEGY_RESET",
                )
            wallet["positions"] = []
            if topup_idr > 0:
                wallet["cash_idr"] = float(wallet.get("cash_idr", 0)) + topup_idr
                wallet["initial_cash_idr"] = float(wallet.get("initial_cash_idr", 0)) + topup_idr
                wallet["initial_cash_usd"] = float(wallet.get("initial_cash_usd", INITIAL_CASH_USD)) + topup_idr / rate
                wallet.setdefault("capital_contributions", []).append({
                    "operation_id": operation_id,
                    "amount_idr": round(topup_idr, 2),
                    "timestamp": now(),
                    "reason": "V29 paper capital contribution; historical PnL basis adjusted transparently",
                })
            applied.append(operation_id)
            wallet["capital_adjustment_ids"] = applied[-100:]
            v29_skip_entries = True
            price_map, closed_symbols = {}, {p["symbol"] for p in current_positions}
            print(
                f"[V29 RESET] closed={len(current_positions)} "
                f"topup=Rp{topup_idr:,.0f}; new entries paused for this reset scan."
            )
        else:
            price_map, closed_symbols = manage_positions(wallet, rate)
            enforce_v33_daily_stop(wallet, price_map, rate)

    signals, universe_count = scan(rate, [p["symbol"] for p in wallet["positions"]])
    market_learning = collect_learning_observations(signals)
    v38_news_state = {"fetched_at": now(), "method": "V43 legacy analyst/news panel disabled"}
    apply_symbol_learning(signals, wallet)
    apply_ai_predictions(signals, wallet, market_learning)
    apply_ai_market_gate(signals)
    global_blocked, global_metrics = global_expectancy_gate(wallet)
    for signal in signals:
        signal["global_expectancy_blocked"] = global_blocked
        signal["global_trade_expectancy_pct"] = global_metrics["expectancy_pct"]
        signal["global_trade_profit_factor"] = global_metrics["profit_factor"]
    risk_off = apply_market_regime_filter(signals)
    if risk_off:
        print("[RISK-OFF] V31 balanced mode: allow only coins with confirmed short-term recovery and strong buy flow.")
    for signal in signals:
        entry_reasons = entry_quality_reasons(signal)
        v24_reasons = v24_pre_mover_entry_reasons(signal)
        technical_reasons = v26_technical_entry_reasons(signal)
        signal["v22_entry_eligible"] = not entry_reasons
        signal["v24_pre_mover_entry_eligible"] = not v24_reasons
        signal["v26_technical_entry_eligible"] = not technical_reasons
        signal["v24_pre_mover_filter_reasons"] = v24_reasons
        signal["v26_technical_filter_reasons"] = technical_reasons
        # V43: PRE-MOVER + rising WHALE FLOW is mandatory; technical is optional support only.
        signal["entry_eligible"] = not v24_reasons
        signal["entry_path"] = (
            "DUAL_CONFIRMATION" if not technical_reasons and not v24_reasons else
            ("PREMOVER_WHALE_FLOW" if not v24_reasons else None)
        )
        signal["entry_filter_reasons"] = technical_reasons if technical_reasons else v24_reasons
        signal["v28_premover_tier"] = signal.get("v28_premover_tier", "PRE-MOVER EARLY")
        signal["v28_ai_soft_penalty"] = 0.15 if signal.get("ai_market_risk_blocked", False) else 0.0
        signal["v28_entry_decision_reason"] = " | ".join(
            (v24_reasons if not signal["v24_pre_mover_entry_eligible"] else [])
            + (technical_reasons if not signal["v26_technical_entry_eligible"] else [])
        ) or "Lolos jalur entry V27"
    if not fresh_wallet and not v29_skip_entries and not v34_skip_entries and not v42_skip_entries:
        timed_out = apply_momentum_timeout(wallet, signals, rate, price_map)
        closed_symbols.update(timed_out)
        closed_symbols.update(apply_v34_position_intelligence(wallet, signals, price_map, rate))
        open_positions(wallet, signals, rate, price_map, closed_symbols)
    elif v34_skip_entries:
        print("[V34 TRANSITION] Skip fresh entries on migration scan after closing all V33 positions.")
    elif v42_skip_entries:
        print("[V42 RESET] First scan after reset: collect radar observations; entries start on next scan.")
    elif v29_skip_entries:
        print("[V29 RESET] Skip fresh entries for one scan after closing legacy positions.")
    else:
        print("[INFO] Reset scan only: skip new entries until the next scheduled scan.")

    price_map.update(prices([position["symbol"] for position in wallet["positions"]]))
    summary = update_wallet_summary(wallet, rate, price_map)
    ai_market_brief = None  # V43 legacy AI Market Analyst panel removed.


    radar_rows = []
    for item in signals:
        assessment = v42_premover_whale_assessment(item)
        item["v42_radar"] = assessment
        radar_rows.append({"timestamp":now(),"symbol":item.get("symbol"),"radar_score":assessment["score"],
            "eligible":assessment["eligible"],"whale_alert":assessment["whale_alert"],
            "whale_alert_level":assessment["whale_alert_level"],"flow_score":assessment["flow_score"],
            "buy_pressure_pct":assessment["buy_pressure_pct"],"quote_acceleration":assessment["quote_acceleration"],
            "rvol":assessment["rvol"],"return_15m_pct":assessment["return_15m_pct"],
            "change_24h_pct":assessment["change_24h_pct"],"mover_1h_rank":item.get("mover_1h_rank"),
            "mover_24h_rank":item.get("mover_24h_rank")})
    history = wallet.setdefault("v42_radar_observations", [])
    history.extend(radar_rows)
    wallet["v42_radar_observations"] = history[-3000:]
    save(SIGNALS, {
        "generated_at": now(),
        "agent_version": "45.0",
        "v42_radar_summary": {"candidates":sum(1 for x in radar_rows if x["eligible"]),
            "strong_whale_alerts":sum(1 for x in radar_rows if x["whale_alert"]),
            "tracked_this_scan":len(radar_rows)},
        "v43_strategy": {"cash_reserve_idr": CASH_RESERVE_IDR, "swing_top20_24h_plus_top1_1h_enabled": True, "entry_lanes": ["TECHNICAL", "PREMOVER_WHALE_FLOW", "DUAL_CONFIRMATION", "SWING_PULLBACK_REBOUND"]},
        "currency": "IDR",
        "usd_idr": round(rate, 2),
        "universe_pairs_considered": universe_count,
        "assumptions": {
            "initial_cash_usd": INITIAL_CASH_USD,
            "usdt_approx_usd": True,
            "cost_per_side_pct": COST * 100,
            "fee_per_side_pct": FEE_PER_SIDE * 100,
            "slippage_per_side_pct": SLIPPAGE_PER_SIDE * 100,
            "cost_model_version": "V19_FEE_SLIPPAGE",
            "stop_loss_pct": V33_FIXED_SL_PCT * 100,
            "take_profit_pct": V33_FIXED_SL_PCT * V33_FIXED_TP_R_MULTIPLE * 100,
            "fixed_take_profit_enabled": True,
            "v33_entry_nominal_idr": V33_ENTRY_IDR,
            "v34_entry_nominal_idr": V34_ENTRY_IDR,
            "v34_coin_win_rate_min_samples": V34_COIN_MIN_SAMPLES,
            "v34_coin_win_rate_warning_below_pct": V34_COIN_MAX_WIN_RATE,
            "v34_historical_wr_exit_requires_weak_momentum": True,
            "v34_historical_wr_is_not_standalone_exit": True,
            "v35_confidence_adjusted_risk_enabled": True,
            "v35_coin_min_samples_for_risk_exit": V35_MIN_COIN_SAMPLES,
            "v35_exit_requires_pf_expectancy_momentum_and_loss": True,
            "v36_entry_logic": "Legacy V36: Top 10 current 1H movers only; proven WR/PF/expectancy gets Rp10T, collecting history gets Rp100B",
            "v38_entry_logic": "Retired as an entry trigger in V41; current mover ranks are never a BUY trigger.",
            "v43_entry_logic": "Technical, early pre-mover/flow, atau swing pullback-rebound dapat qualify secara independen; Top-3 24H swing hanya setelah pullback, volume tinggi dan rebound.",
            "v38_top_1h_rank": V38_TOP_1H_RANK,
            "v38_top_24h_rank": V38_TOP_24H_RANK,
            "v38_orderbook_confirmation_required": False,
            "v38_news_sources": list(V38_NEWS_FEEDS),
            "v36_top10_1h_required": False,
            "v36_big_entry_idr": V36_BIG_ENTRY_IDR,
            "v36_learning_entry_idr": V36_LEARNING_ENTRY_IDR,
            "v36_min_coin_samples": V36_MIN_COIN_SAMPLES,
            "v36_min_method_samples": V36_MIN_METHOD_SAMPLES,
            "v36_min_win_rate_pct": V36_MIN_WIN_RATE_PCT,
            "v36_min_profit_factor": V36_MIN_PROFIT_FACTOR,
            "v36_min_expectancy_pct": V36_MIN_EXPECTANCY_PCT,
            "v36_portfolio_risk_cap_pct": V36_PORTFOLIO_RISK_CAP_PCT * 100,
            "v36_daily_loss_cap_pct": V36_DAILY_LOSS_CAP_PCT * 100,
            "v35_entry_logic_unchanged": False,
            "v35_min_method_samples_for_warning": V35_MIN_METHOD_SAMPLES,
            "v35_weak_profit_factor": V35_WEAK_PF,
            "v35_weak_expectancy_pct": V35_WEAK_EXPECTANCY_PCT,
            "v35_exit_loss_threshold_pct": V35_EXIT_LOSS_PCT,
            "v35_wr_confidence_interval": "95_PERCENT_WILSON_LOWER_BOUND",
            "v33_daily_loss_pct_of_entry_notional": V33_DAILY_ENTRY_LOSS_PCT * 100,
            "v33_risk_reward_ratio": V33_FIXED_TP_R_MULTIPLE,
            "v33_portfolio_stop_risk_cap_pct": V33_MAX_PORTFOLIO_RISK_PCT * 100,
            "signal_score_is_probability": False,
            "max_open_positions": MAX_POS,
            "slot_allocation_pct_initial_equity": SLOT_ALLOCATION_PCT * 100,
            "max_deployment_pct_initial_equity": MAX_DEPLOYMENT_PCT * 100,
            "cash_reserve_idr": CASH_RESERVE_IDR,
            "fixed_allocation_per_slot_idr": round(float(wallet["initial_cash_idr"]) * SLOT_ALLOCATION_PCT, 2),
            "btc_market_risk_filter_enabled": True,
            "v31_balanced_risk_off_recovery_enabled": True,
            "v31_risk_off_max_exposure_pct": float(os.getenv("V31_RISK_OFF_MAX_EXPOSURE_PCT", "12")),
            "v31_risk_off_position_size_pct": 0.35,
            "negative_hold_timeout_minutes": 0,
            "time_based_loss_exit_enabled": False,
            "multi_timeframe_structure_exit_scans": 3,
            "negative_hold_min_pnl_pct": NEGATIVE_HOLD_MIN_PNL_PCT,
            "min_momentum_entry_rvol": MIN_MOMENTUM_ENTRY_RVOL,
            "min_rebound_entry_rvol": MIN_REBOUND_ENTRY_RVOL,
            "reentry_cooldown_minutes": REENTRY_COOLDOWN_MINUTES,
            "trailing_stop_activation_pct": TRAIL_ACTIVATE_PCT * 100,
            "trailing_stop_distance_pct": TRAIL_DISTANCE_PCT * 100,
            "trailing_stop_atr_multiplier": TRAIL_ATR_MULTIPLIER,
            "trailing_stop_min_distance_pct": TRAIL_MIN_DISTANCE_PCT * 100,
            "trailing_stop_max_distance_pct": TRAIL_MAX_DISTANCE_PCT * 100,
            "max_open_positions": MAX_POS,
            "structure_exit_min_pnl_pct": V22_STRUCTURE_EXIT_MIN_PNL_PCT,
            "max_entry_return_15m_pct": MAX_ENTRY_RET15_PCT,
            "max_entry_return_30m_pct": MAX_ENTRY_RET30_PCT,
            "max_entry_change_24h_pct": MAX_ENTRY_CHANGE24_PCT,
            "min_rebound_score": MIN_REBOUND_SCORE,
            "min_strong_rebound_score": MIN_STRONG_REBOUND_SCORE,
            "min_rebound_rvol": MIN_REBOUND_RVOL,
            "history_5m_candles": KLINES_5M_LIMIT,
            "history_1h_candles": KLINES_1H_LIMIT,
            "closed_candles_only": True,
            "scan_interval_minutes": 5,
            "strategy_version": "V43_MULTI_LANE_PREMOVER_TECHNICAL_SWING",
            "entry_methods": ["TECHNICAL", "PREMOVER_WHALE_FLOW", "DUAL_CONFIRMATION", "SWING_PULLBACK_REBOUND"],
            "technical_lane": "INDEPENDENT_ENTRY_LANE_ALLOWED",
            "premover_lane": "OPTIONAL_INDEPENDENT_EARLY_FLOW_LANE",
            "mover_ranking_size": 20,
            "premover_rvol_is_hard_gate": False,
            "technical_only_entry_allowed": True,
            "rising_order_flow_required": False,
            "max_orderbook_spread_pct_for_entry": 0.10,
            "mover_radar_enabled": True,
            "premover_entry_is_relaxed": True,
            "v24_pre_mover_enabled": V24_PREMOVER_ENABLED,
            "v24_whale_flow_is_proxy_not_wallet_identity": True,
            "v24_min_whale_score": V24_MIN_WHALE_SCORE,
            "v24_min_buy_pressure_pct": V24_MIN_BUY_PRESSURE,
            "v24_min_quote_acceleration": V24_MIN_QUOTE_ACCELERATION,
            "ai_model": "distance_weighted_nearest_patterns_15m_30m_60m",
            "ai_entry_gate_enabled": AI_MARKET_GATE_ENABLED,
            "ai_probability_role": "bearish_veto_only_when_medium_or_high_confidence_and_15m_30m_agree",
            "ai_market_min_confidence": AI_MARKET_MIN_CONFIDENCE,
            "ai_market_max_probability_15m": AI_MARKET_MAX_PROB_15M,
            "ai_market_max_probability_30m": AI_MARKET_MAX_PROB_30M,
            "coin_entry_gate_min_closed_trades": MIN_CLOSED_TRADES_FOR_COIN_GATE,
            "coin_entry_gate_min_profit_factor": COIN_MIN_PROFIT_FACTOR,
            "global_expectancy_lookback_trades": GLOBAL_EXPECTANCY_LOOKBACK,
            "global_min_profit_factor": GLOBAL_MIN_PROFIT_FACTOR,
            "global_min_expectancy_pct": GLOBAL_MIN_EXPECTANCY_PCT,
            "ai_label_bullish_net_threshold_pct": 0.0,
            "ai_observation_cadence_minutes": {"15m": 15, "30m": 30, "60m": 60},
            "ai_min_training_trades": 0,
            "ai_learning_symbols": LEARNING_SYMBOL_LIMIT,
            "ai_min_per_coin_samples": LEARNING_MIN_COIN_SAMPLES,
            "ai_min_global_samples": LEARNING_MIN_GLOBAL_SAMPLES,
            "ai_observation_horizons_minutes": [15, 30, 60],
            "ai_cold_start_policy": "configurable_confirmed_momentum_rules",
            "risk_check_interval_minutes": 5,
            "max_momentum_weak_hours": MOMENTUM_WEAK_TIMEOUT_HOURS,
            "weak_profit_lock_net_pct": WEAK_PROFIT_LOCK_PCT,
            "weak_timeout_closes_losing_positions": False,
            "strong_pump_only_entry": False,
            "risk_candle_interval": "1m",
            "stop_loss_priority_if_both_hit_same_candle": True,
            "entry_analysis_timeframes": ["5m", "15m", "1h"],
            "chart_payload_enabled": True,
            "hold_policy": "Preserve V18 trailing (+0.8% activation, +0.2% lock, 1.5% peak distance, 1.8% hard stop); V21 removes global entry pause and capital/position caps; preserves per-coin risk, bearish AI veto, MTF entry and trailing protection.",
            "trailing_stop_enabled": True,
            "trailing_stop_activation_pct": TRAIL_ACTIVATE_PCT * 100,
            "trailing_stop_lock_pct": TRAIL_LOCK_PCT * 100,
            "trailing_stop_distance_pct": TRAIL_DISTANCE_PCT * 100,
            "momentum_timeout_exit_enabled": False,
            "momentum_timeout_profit_only": False,
            "cash_reserve_enabled": True,
            "swing_stop_loss_pct": float(os.getenv("SWING_STOP_LOSS_PCT", "2.5")),
            "swing_take_profit_pct": float(os.getenv("SWING_TAKE_PROFIT_PCT", "8.0")),
            "entry_quality_gate_enabled": True,
            "entry_gate_uses_configured_momentum_thresholds": True,
            "strategies": ["V21_MULTI_TIMEFRAME_AI_OBSERVATION"],
        },
        "signals": signals,
    })

    counts = {}
    for signal in signals:
        counts[signal["status"]] = counts.get(signal["status"], 0) + 1
    print("[INFO] Signal categories:", json.dumps(counts, ensure_ascii=False))
    print("[DONE]", json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
