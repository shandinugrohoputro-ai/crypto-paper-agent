import unittest
from unittest.mock import patch
from sim_bot import v43_entry_lane, v43_early_entry_eligible, v43_swing_entry_eligible


class V43EntryLaneTests(unittest.TestCase):
    def technical_setup(self):
        return {
            "symbol": "TECHUSDT", "mover_1h_rank": 4, "mover_24h_rank": 8,
            "score": 72, "v17_score": 66, "rvol": 0.9, "rsi_5m": 56,
            "return_15m_pct": 0.6, "return_1h_pct": 1.2, "change_24h_pct": 7,
            "trend_5m": "BULLISH", "trend_15m": "BULLISH",
            "v24_whale_flow_score": 20, "buy_pressure_pct": 48,
            "v26_quote_acceleration_3x5m": 0.7,
        }

    def test_technical_can_enter_without_whale_or_premover(self):
        signal = self.technical_setup()
        self.assertTrue(v43_early_entry_eligible(signal))
        self.assertEqual(v43_entry_lane(signal), "TECHNICAL")

    def test_top1_one_hour_is_not_chased(self):
        signal = self.technical_setup() | {"mover_1h_rank": 1}
        self.assertFalse(v43_early_entry_eligible(signal))

    def test_top3_24h_requires_separate_swing_pullback_lane(self):
        signal = self.technical_setup() | {
            "mover_24h_rank": 2, "quote_volume_24h_usdt": 8_000_000,
            "distance_from_24h_high_pct": -3.0, "rebound_confirmed": True,
            "rebound_score": 68, "rvol": 1.2, "return_15m_pct": 0.4,
        }
        self.assertTrue(v43_swing_entry_eligible(signal))
        self.assertEqual(v43_entry_lane(signal), "SWING_PULLBACK_REBOUND")

    def test_top3_24h_without_pullback_rebound_is_not_bought(self):
        signal = self.technical_setup() | {
            "mover_24h_rank": 2, "quote_volume_24h_usdt": 8_000_000,
            "distance_from_24h_high_pct": -0.1, "rebound_confirmed": False,
            "rebound_score": 30, "rvol": 1.2,
        }
        self.assertFalse(v43_swing_entry_eligible(signal))
        self.assertIsNone(v43_entry_lane(signal))

    def test_swing_requires_liquid_volume(self):
        signal = self.technical_setup() | {
            "mover_24h_rank": 2, "quote_volume_24h_usdt": 500_000,
            "distance_from_24h_high_pct": -3.0, "rebound_confirmed": True,
            "rebound_score": 68, "rvol": 1.2,
        }
        self.assertFalse(v43_swing_entry_eligible(signal))


if __name__ == "__main__":
    unittest.main()
