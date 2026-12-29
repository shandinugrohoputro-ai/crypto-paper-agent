import unittest
from unittest.mock import patch
from sim_bot import v41_entry_block_reasons, v41_pre_mover_prediction, v41_orderflow_entry_ok


class V41StrategyRepairTests(unittest.TestCase):
    def early_signal(self):
        return {
            "symbol": "EARLYUSDT",
            "score": 88,
            "mover_1h_rank": 999,
            "mover_24h_rank": 999,
            "ai_future_top10_1h_probability": 0.24,
            "ai_future_top10_1h_samples": 80,
            "ai_future_top20_24h_probability": 0.29,
            "ai_future_top20_24h_samples": 80,
            "trend_15m": "BULLISH",
            "trend_1h": "BULLISH",
            "v24_pre_mover_candidate": True,
            "v24_whale_flow_score": 90,
            "buy_pressure_pct": 68,
            "buy_pressure_change_pct": 2.0,
            "v26_quote_acceleration_3x5m": 1.6,
            "return_15m_pct": 0.8,
            "return_1h_pct": 1.2,
            "change_24h_pct": 5.0,
            "volume_ratio_15m": 1.2,
            "rsi_5m": 58,
        }

    def test_entry_pause_blocks_all_new_entries(self):
        with patch("sim_bot.V41_ENTRY_ENABLED", False):
            self.assertTrue(v41_entry_block_reasons(self.early_signal()))

    def test_predicted_future_mover_before_rank_is_eligible(self):
        signal = self.early_signal()
        result = v41_pre_mover_prediction(signal)
        self.assertTrue(result["eligible"])
        self.assertEqual(result["target"], "BOTH")
        self.assertEqual(v41_entry_block_reasons(signal), [])

    def test_already_ranked_coin_is_rejected_as_late_entry(self):
        signal = self.early_signal() | {"mover_1h_rank": 7}
        result = v41_pre_mover_prediction(signal)
        self.assertFalse(result["eligible"])
        self.assertIn("Sudah masuk target mover", result["reason"])

    def test_low_forward_probability_is_rejected(self):
        signal = self.early_signal() | {"ai_future_top10_1h_probability": 0.04,
            "ai_future_top20_24h_probability": 0.05}
        with patch("sim_bot.V41_MIN_TOP10_1H_PROBABILITY", 0.12), patch("sim_bot.V41_MIN_TOP20_24H_PROBABILITY", 0.18):
            result = v41_pre_mover_prediction(signal)
            self.assertEqual(result["mode"], "RULE_CONFIRMED_EARLY_RADAR")
            self.assertIsNone(result["probability"])

    def test_insufficient_forward_samples_can_use_confirmed_v42_early_radar(self):
        signal = self.early_signal() | {"ai_future_top10_1h_samples": 12,
            "ai_future_top20_24h_samples": 15}
        with patch("sim_bot.V41_MIN_FORWARD_SAMPLES", 40):
            result = v41_pre_mover_prediction(signal)
            self.assertTrue(result["eligible"])
            self.assertEqual(result["mode"], "RULE_CONFIRMED_EARLY_RADAR")
            self.assertIsNone(result["probability"])

    def test_tight_spread_technical_pre_mover_can_pass_without_full_book_confirmation(self):
        signal = self.early_signal() | {
            "v38_orderbook_checked": True,
            "v38_orderbook_confirmed": False,
            "v38_orderbook_spread_pct": 0.0368,
            "buy_pressure_pct": 56.7,
            "v24_quote_volume_acceleration_15m": 1.636,
            "v26_technical_entry_eligible": True,
            "trend_15m": "BULLISH",
        }
        with patch("sim_bot.v26_technical_entry_ok", return_value=True):
            self.assertTrue(v41_orderflow_entry_ok(signal))

    def test_wide_spread_without_book_confirmation_stays_blocked(self):
        signal = self.early_signal() | {
            "v38_orderbook_checked": True,
            "v38_orderbook_confirmed": False,
            "v38_orderbook_spread_pct": 0.25,
            "buy_pressure_pct": 60,
            "v24_quote_volume_acceleration_15m": 1.8,
            "v26_technical_entry_eligible": True,
        }
        with patch("sim_bot.v26_technical_entry_ok", return_value=True):
            self.assertFalse(v41_orderflow_entry_ok(signal))


if __name__ == "__main__":
    unittest.main()
