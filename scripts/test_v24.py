import unittest

import sim_bot


class V24WhaleFlowTests(unittest.TestCase):
    def test_strong_early_flow_scores_high(self):
        score, reasons = sim_bot.v24_whale_flow_score(
            buy_pressure_pct=67, buy_pressure_delta_pct=9,
            quote_acceleration=2.4, rvol=2.0, range_12_pct=2.0,
            close_location=0.82, price_above_ema9=True, ema9_rising=True,
        )
        self.assertGreaterEqual(score, 90)
        self.assertIn("Taker-buy share dominan", reasons)

    def test_weak_flow_does_not_score_as_whale(self):
        score, _ = sim_bot.v24_whale_flow_score(
            buy_pressure_pct=49, buy_pressure_delta_pct=-1,
            quote_acceleration=0.8, rvol=0.7, range_12_pct=6.0,
            close_location=0.3, price_above_ema9=False, ema9_rising=False,
        )
        self.assertLess(score, sim_bot.V24_MIN_WHALE_SCORE)

    def test_premover_entry_respects_safety_gates(self):
        signal = {
            "v24_pre_mover_candidate": True, "v24_whale_flow_score": 90,
            "buy_pressure_pct": 60, "buy_pressure_change_pct": 2,
            "v26_quote_acceleration_3x5m": 1.4,
            "market_risk_off": False, "learning_blocked": False,
            "ai_market_risk_blocked": False, "trend_1h": "NEUTRAL",
            "trend_15m": "BULLISH", "trend_5m": "BULLISH",
            "trigger_5m_confirmed": True, "v17_score": 65,
            "volume_ratio_15m": 1.1, "rsi_5m": 59,
            "return_15m_pct": 0.6, "return_1h_pct": 1.2,
            "change_24h_pct": 4.0,
        }
        self.assertTrue(sim_bot.v24_pre_mover_entry_ok(signal))
        # V28: AI bearish output is advisory, not a standalone hard veto.
        signal["ai_market_risk_blocked"] = True
        self.assertTrue(sim_bot.v24_pre_mover_entry_ok(signal))
        # Hard market and structure safety gates must still block entries.
        signal["market_risk_off"] = True
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))
        signal["market_risk_off"] = False
        signal["trend_1h"] = "BEARISH"
        signal["trend_15m"] = "BEARISH"
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))

    def test_no_chasing_extended_mover(self):
        signal = {
            "v24_pre_mover_candidate": True, "v24_whale_flow_score": 95,
            "market_risk_off": False, "learning_blocked": False,
            "ai_market_risk_blocked": False, "trend_1h": "BULLISH",
            "trend_15m": "BULLISH", "trend_5m": "BULLISH",
            "trigger_5m_confirmed": True, "v17_score": 80,
            "volume_ratio_15m": 2, "rsi_5m": 65,
            "return_15m_pct": 1.8, "return_1h_pct": 4.0,
            "change_24h_pct": 10.0,
        }
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))


if __name__ == "__main__":
    unittest.main()
