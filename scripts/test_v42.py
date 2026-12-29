import unittest
from unittest.mock import patch
from sim_bot import v42_premover_whale_assessment, v41_pre_mover_prediction


class V42EarlyRadarTests(unittest.TestCase):
    def strong_early_signal(self):
        return {
            "symbol": "EARLYUSDT", "mover_1h_rank": 999, "mover_24h_rank": 999,
            "v24_whale_flow_score": 90, "buy_pressure_pct": 68,
            "buy_pressure_change_pct": 2.0, "v26_quote_acceleration_3x5m": 1.6,
            "rvol": 1.2, "volume_ratio_15m": 1.2, "return_15m_pct": 1.2,
            "change_24h_pct": 5.0, "trend_15m": "BULLISH", "trend_1h": "BULLISH",
            "v26_accumulation_quality_score": 85, "v26_compression_range_pct": 1.5,
        }

    def test_strong_pre_mover_and_whale_flow_is_detected_before_rank(self):
        result = v42_premover_whale_assessment(self.strong_early_signal())
        self.assertTrue(result["eligible"])
        self.assertTrue(result["whale_alert"])
        self.assertGreaterEqual(result["score"], 72)

    def test_already_ranked_coin_is_never_eligible(self):
        signal = self.strong_early_signal() | {"mover_1h_rank": 4}
        result = v42_premover_whale_assessment(signal)
        self.assertFalse(result["eligible"])
        self.assertTrue(result["ranked_target_already"])

    def test_overextended_15m_move_is_rejected(self):
        signal = self.strong_early_signal() | {"return_15m_pct": 4.2}
        self.assertFalse(v42_premover_whale_assessment(signal)["eligible"])

    def test_forward_model_can_be_used_when_sample_is_mature(self):
        signal = self.strong_early_signal() | {
            "ai_future_top10_1h_probability": 0.24,
            "ai_future_top10_1h_samples": 80,
            "ai_future_top20_24h_probability": 0.10,
            "ai_future_top20_24h_samples": 80,
        }
        with patch("sim_bot.V41_MIN_FORWARD_SAMPLES", 40), patch("sim_bot.V41_MIN_TOP10_1H_PROBABILITY", 0.12):
            result = v41_pre_mover_prediction(signal)
        self.assertTrue(result["eligible"])
        self.assertEqual(result["mode"], "LEARNED_FORWARD")
        self.assertEqual(result["target"], "BOTH")

    def test_early_radar_requires_buy_pressure_to_be_increasing(self):
        signal = self.strong_early_signal() | {"buy_pressure_change_pct": 0.0}
        result = v42_premover_whale_assessment(signal)
        self.assertFalse(result["eligible"])

    def test_early_radar_fallback_does_not_fabricate_probability(self):
        with patch("sim_bot.V41_MIN_FORWARD_SAMPLES", 40):
            result = v41_pre_mover_prediction(self.strong_early_signal())
        self.assertTrue(result["eligible"])
        self.assertEqual(result["target"], "EARLY_RADAR")
        self.assertIsNone(result["probability"])


if __name__ == "__main__":
    unittest.main()
