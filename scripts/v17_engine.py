"""V17 multi-timeframe market structure and chart payload helpers."""


def _values(raw, index):
    return [float(row[index]) for row in raw]


def _ema(values, period):
    if not values:
        return []
    alpha = 2.0 / (period + 1.0)
    out = [values[0]]
    for value in values[1:]:
        out.append(alpha * value + (1.0 - alpha) * out[-1])
    return out


def _rsi(values, period=14):
    if len(values) <= period:
        return [50.0] * len(values)
    out = [50.0] * len(values)
    gains = [max(values[i] - values[i - 1], 0.0) for i in range(1, len(values))]
    losses = [max(values[i - 1] - values[i], 0.0) for i in range(1, len(values))]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(values)):
        if i > period:
            avg_gain = (avg_gain * (period - 1) + gains[i - 1]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i - 1]) / period
        out[i] = 100.0 if avg_loss == 0 and avg_gain else (50.0 if avg_loss == 0 else 100.0 - 100.0 / (1.0 + avg_gain / avg_loss))
    return out


def _macd_hist(values):
    fast, slow = _ema(values, 12), _ema(values, 26)
    line = [a - b for a, b in zip(fast, slow)]
    signal = _ema(line, 9)
    return [a - b for a, b in zip(line, signal)]


def _chart_rows(raw, limit=80):
    if not raw:
        return []
    close = _values(raw, 4)
    e20, e50, e200 = _ema(close, 20), _ema(close, 50), _ema(close, 200)
    rows = []
    for i, row in enumerate(raw[-limit:], start=max(0, len(raw) - limit)):
        rows.append([
            int(row[0]), float(row[1]), float(row[2]), float(row[3]), float(row[4]),
            float(row[5]), round(e20[i], 12), round(e50[i], 12), round(e200[i], 12),
        ])
    return rows


def analyze_timeframes(raw5, raw15, raw1h):
    c5, h5, l5, v5 = _values(raw5, 4), _values(raw5, 2), _values(raw5, 3), _values(raw5, 5)
    c15, h15, l15, v15 = _values(raw15, 4), _values(raw15, 2), _values(raw15, 3), _values(raw15, 5)
    c1h = _values(raw1h, 4)
    e20_5, e50_5 = _ema(c5, 20), _ema(c5, 50)
    e20_15, e50_15 = _ema(c15, 20), _ema(c15, 50)
    e20_1h, e50_1h, e200_1h = _ema(c1h, 20), _ema(c1h, 50), _ema(c1h, 200)
    rsi5, rsi15, hist5 = _rsi(c5), _rsi(c15), _macd_hist(c5)
    last = c5[-1] if c5 else 0.0
    last15 = c15[-1] if c15 else 0.0
    trend1h = "UNKNOWN"
    if len(c1h) >= 200:
        trend1h = "BULLISH" if c1h[-1] > e20_1h[-1] > e50_1h[-1] > e200_1h[-1] else ("BEARISH" if c1h[-1] < e20_1h[-1] < e50_1h[-1] else "NEUTRAL")
    elif len(c1h) >= 50:
        trend1h = "BULLISH" if c1h[-1] > e20_1h[-1] > e50_1h[-1] else ("BEARISH" if c1h[-1] < e20_1h[-1] < e50_1h[-1] else "NEUTRAL")
    trend15 = "UNKNOWN"
    if len(c15) >= 50:
        trend15 = "BULLISH" if c15[-1] > e20_15[-1] > e50_15[-1] else ("BEARISH" if c15[-1] < e20_15[-1] < e50_15[-1] else "NEUTRAL")
    trend5 = "BULLISH" if len(c5) >= 50 and c5[-1] > e20_5[-1] > e50_5[-1] else ("BEARISH" if len(c5) >= 50 and c5[-1] < e20_5[-1] < e50_5[-1] else "NEUTRAL")
    avg5 = sum(v5[-21:-1]) / max(1, len(v5[-21:-1]))
    rvol5 = v5[-1] / avg5 if avg5 else 0.0
    avg15 = sum(v15[-21:-1]) / max(1, len(v15[-21:-1]))
    rvol15 = v15[-1] / avg15 if avg15 else 0.0
    buy_quote = sum(float(row[10]) for row in raw5[-3:])
    total_quote = sum(float(row[7]) for row in raw5[-3:])
    buy_pressure = buy_quote / total_quote if total_quote else 0.5
    macd_rising = len(hist5) >= 3 and hist5[-1] > hist5[-2] > hist5[-3]
    ema20_rising = len(e20_5) >= 4 and e20_5[-1] > e20_5[-4]
    trigger5 = bool(last > e20_5[-1] and ema20_rising and rsi5[-1] >= 48 and macd_rising and buy_pressure >= 0.50)
    support = min(l15[-32:]) if l15 else last15
    resistance = max(h15[-32:]) if h15 else last15
    support_distance = ((last15 / support) - 1.0) * 100 if support else 0.0
    ret15 = ((last15 / c15[-2]) - 1.0) * 100 if len(c15) >= 2 else 0.0
    ema_distance = ((last15 / e20_15[-1]) - 1.0) * 100 if e20_15 and e20_15[-1] else 0.0
    score = 0
    score += 25 if trend1h == "BULLISH" else (14 if trend1h == "NEUTRAL" else 0)
    score += 25 if trend15 == "BULLISH" else (12 if trend15 == "NEUTRAL" else 0)
    score += 25 if trigger5 else 0
    score += 8 if 45 <= rsi15[-1] <= 68 else (4 if 40 <= rsi15[-1] < 45 else 0)
    score += 7 if macd_rising else 0
    score += 5 if rvol15 >= 1.1 else (2 if rvol15 >= 0.85 else 0)
    score += 5 if 0 <= support_distance <= 4.5 else 0
    score = min(score, 100)
    ready = bool(score >= 70 and trend1h not in ("BEARISH", "UNKNOWN") and trend15 not in ("BEARISH", "UNKNOWN") and trigger5 and rsi15[-1] >= 42 and ret15 <= 3.5 and ema_distance <= 3.0)
    atr = sum((h5[i] - l5[i]) for i in range(max(0, len(h5)-14), len(h5))) / max(1, min(14, len(h5)))
    metrics = {
        "trend_1h": trend1h, "trend_15m": trend15, "trend_5m": trend5,
        "v17_score": score, "v17_entry_ready": ready, "trigger_5m_confirmed": trigger5,
        "rsi_15m": round(rsi15[-1], 2) if rsi15 else 50,
        "rvol_5m": round(rvol5, 2), "volume_ratio_15m": round(rvol15, 2),
        "buy_pressure_5m_pct": round(buy_pressure * 100, 2),
        "ema20_15m": e20_15[-1] if e20_15 else 0.0,
        "ema20_distance_15m_pct": round(ema_distance, 3),
        "support_15m": support, "resistance_15m": resistance,
        "support_distance_15m_pct": round(support_distance, 3),
        "return_15m_candle_pct": round(ret15, 3),
        "macd_hist_5m_pct": round((hist5[-1] / last * 100) if hist5 and last else 0.0, 5),
        "atr_5m_pct": round((atr / last * 100) if last else 0.0, 3),
        "v17_entry_reason": "Konfluensi multi-timeframe terkonfirmasi" if ready else "Menunggu tren 1H/15m dan trigger 5m searah",
    }
    chart = {"5m": _chart_rows(raw5, 100), "15m": _chart_rows(raw15, 80), "1h": _chart_rows(raw1h, 72)}
    return {"metrics": metrics, "chart": chart}
