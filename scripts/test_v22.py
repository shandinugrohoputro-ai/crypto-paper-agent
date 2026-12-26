import unittest

import sim_bot


class V22RiskTests(unittest.TestCase):
    def test_atr_trailing_distance_has_minimum_clamp(self):
        candles = []
        for i in range(15):
            close = 100.0
            candles.append([i, close, 100.05, 99.95, close, 1])
        distance = sim_bot.atr_trailing_distance(candles, 100.0)
        self.assertGreaterEqual(distance, 100.0 * sim_bot.TRAIL_MIN_DISTANCE_PCT)

    def test_atr_trailing_distance_has_maximum_clamp(self):
        candles = []
        for i in range(15):
            close = 100.0
            candles.append([i, close, 104.0, 96.0, close, 1])
        distance = sim_bot.atr_trailing_distance(candles, 100.0)
        self.assertLessEqual(distance, 100.0 * sim_bot.TRAIL_MAX_DISTANCE_PCT)

    def test_entry_gate_rejects_overheated_rsi(self):
        signal = {
            "market_risk_off": False,
            "learning_blocked": False,
            "ai_market_risk_blocked": False,
            "v17_entry_ready": True,
            "trend_1h": "BULLISH",
            "trend_15m": "BULLISH",
            "trigger_5m_confirmed": True,
            "v17_score": 85,
            "volume_ratio_15m": 1.2,
            "return_15m_pct": 0.5,
            "rsi_5m": 80,
            "strategy": "MOMENTUM",
            "rvol": 1.8,
        }
        reasons = sim_bot.entry_quality_reasons(signal)
        self.assertTrue(any("terlalu panas" in reason for reason in reasons))

    def test_entry_gate_requires_bullish_15m(self):
        signal = {
            "market_risk_off": False,
            "learning_blocked": False,
            "ai_market_risk_blocked": False,
            "v17_entry_ready": True,
            "trend_1h": "BULLISH",
            "trend_15m": "NEUTRAL",
            "trigger_5m_confirmed": True,
            "v17_score": 85,
            "volume_ratio_15m": 1.2,
            "return_15m_pct": 0.5,
            "rsi_5m": 60,
            "strategy": "MOMENTUM",
            "rvol": 1.8,
        }
        reasons = sim_bot.entry_quality_reasons(signal)
        self.assertTrue(any("15m belum bullish" in reason for reason in reasons))


if __name__ == "__main__":
    unittest.main()
