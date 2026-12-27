import unittest
import sim_bot


class V27FlowLedEntryTests(unittest.TestCase):
    def premover_signal(self):
        return {
            "v24_pre_mover_candidate": True,
            "v24_whale_flow_score": sim_bot.V24_MIN_WHALE_SCORE + 5,
            "buy_pressure_pct": 60, "buy_pressure_change_pct": 2,
            "v26_quote_acceleration_3x5m": 1.4, "market_risk_off": False, "premover_learning_blocked": False,
            "ai_market_risk_blocked": False, "trend_1h": "BEARISH",
            "trend_15m": "NEUTRAL", "trend_5m": "BULLISH",
            "trigger_5m_confirmed": False, "v17_score": 48,
            "volume_ratio_15m": 0.62, "rsi_5m": 61,
            "return_15m_pct": 0.3, "return_1h_pct": 2.1,
            "change_24h_pct": 7.0,
        }

    def test_premover_lane_does_not_require_v22_trigger_stack(self):
        self.assertTrue(sim_bot.v24_pre_mover_entry_ok(self.premover_signal()))

    def test_v27_accepts_low_rvol_with_strong_flow(self):
        signal = self.premover_signal()
        signal["rvol"] = 0.38
        self.assertTrue(sim_bot.v24_pre_mover_entry_ok(signal))

    def test_v27_allows_early_1h_reversal(self):
        signal = self.premover_signal()
        signal["trend_1h"] = "BEARISH"
        signal["trend_15m"] = "NEUTRAL"
        signal["trend_5m"] = "BULLISH"
        self.assertTrue(sim_bot.v24_pre_mover_entry_ok(signal))

    def test_v27_blocks_double_bearish_short_trends(self):
        signal = self.premover_signal()
        signal["trend_15m"] = "BEARISH"
        signal["trend_5m"] = "BEARISH"
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))

    def test_premover_lane_still_blocks_falling_knife(self):
        signal = self.premover_signal()
        signal["rsi_5m"] = 25
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))

    def test_premover_lane_blocks_extreme_rsi(self):
        signal = self.premover_signal()
        signal["rsi_5m"] = 85
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))

    def test_technical_gate_is_unchanged(self):
        signal = {
            "market_risk_off": False, "learning_blocked": False,
            "ai_market_risk_blocked": False, "v17_entry_ready": True,
            "trend_1h": "BULLISH", "trend_15m": "BULLISH",
            "trigger_5m_confirmed": True, "v17_score": 75,
            "volume_ratio_15m": 1.0, "return_15m_pct": 0.5,
            "rsi_5m": 60, "strategy": "MOMENTUM", "rvol": 1.8,
        }
        self.assertTrue(sim_bot.entry_quality_ok(signal))

    def test_v26_technical_lane_is_more_responsive_than_v22(self):
        signal = {
            "market_risk_off": False, "learning_blocked": False,
            "ai_market_risk_blocked": False, "trend_1h": "NEUTRAL",
            "trend_15m": "NEUTRAL", "trend_5m": "BULLISH",
            "trigger_5m_confirmed": False, "v17_score": 62,
            "volume_ratio_15m": 0.70, "rsi_5m": 64,
            "return_15m_pct": 0.4, "return_1h_pct": 1.2,
            "change_24h_pct": 5.0,
        }
        self.assertTrue(sim_bot.v26_technical_entry_ok(signal))
        self.assertFalse(sim_bot.entry_quality_ok(signal))

    def test_v26_technical_lane_still_blocks_broad_selloff(self):
        signal = {
            "market_risk_off": False, "learning_blocked": False,
            "ai_market_risk_blocked": False, "trend_1h": "BEARISH",
            "trend_15m": "BEARISH", "trend_5m": "BEARISH",
            "trigger_5m_confirmed": False, "v17_score": 85,
            "volume_ratio_15m": 2.0, "rsi_5m": 60,
            "return_15m_pct": 0.5, "return_1h_pct": 1.0,
            "change_24h_pct": 4.0,
        }
        self.assertFalse(sim_bot.v26_technical_entry_ok(signal))

    def test_v27_future_mover_model_uses_future_top20_labels(self):
        samples = []
        for i in range(50):
            row = {
                "ranking_type": "PREMOVER_RADAR", "horizon_minutes": 60,
                "symbol": f"COIN{i}USDT", "label_future_top1h": 1 if i < 25 else 0,
                "features": {},
            }
            samples.append(row)
        result = sim_bot.predict_future_mover_probability(
            samples, {"symbol": "NEWUSDT"}, 60, "label_future_top1h"
        )
        self.assertEqual(result["status"], "READY")
        self.assertIsNotNone(result["probability"])

    def test_coin_learning_splits_methods(self):
        wallet = {"trades": [
            {"symbol": "ABCUSDT", "entry_path": "TECHNICAL", "pnl_idr": 100, "pnl_pct": 1},
            {"symbol": "ABCUSDT", "entry_path": "PREMOVER_WHALE_FLOW", "pnl_idr": -100, "pnl_pct": -1},
        ], "positions": []}
        report = sim_bot.learning_report(wallet)
        methods = report["symbol_performance"]["ABCUSDT"]["strategy_performance"]
        self.assertEqual(methods["TECHNICAL"]["wins"], 1)
        self.assertEqual(methods["PREMOVER_WHALE_FLOW"]["losses"], 1)


if __name__ == "__main__":
    unittest.main()
