import unittest

from sim_bot import v34_position_risk_assessment


class V34PositionRiskTests(unittest.TestCase):
    def test_small_sample_warns_without_exit(self):
        result = v34_position_risk_assessment(
            {"closed_trades": 4, "win_rate_pct": 25, "profit_factor": 0.1, "expectancy_pct": -1.0},
            {},
            {"trend_5m": "BEARISH", "trend_15m": "BEARISH", "v17_score": 20},
            -2.0,
        )
        self.assertEqual(result["status"], "DATA TERBATAS")
        self.assertFalse(result["exit"])

    def test_low_win_rate_and_weak_momentum_can_exit(self):
        result = v34_position_risk_assessment(
            {"closed_trades": 12, "win_rate_pct": 41.7, "profit_factor": 0.5, "expectancy_pct": -0.4},
            {"closed_trades": 9, "win_rate_pct": 33.3, "profit_factor": 0.6},
            {"trend_5m": "BEARISH", "trend_15m": "BEARISH", "v17_score": 35},
            -0.6,
        )
        self.assertEqual(result["status"], "EXIT")
        self.assertTrue(result["exit"])

    def test_win_rate_alone_does_not_exit_when_momentum_is_bullish(self):
        result = v34_position_risk_assessment(
            {"closed_trades": 15, "win_rate_pct": 40, "profit_factor": 0.7, "expectancy_pct": -0.3},
            {"closed_trades": 10, "win_rate_pct": 40, "profit_factor": 0.8},
            {"trend_5m": "BULLISH", "trend_15m": "BULLISH", "v17_score": 70},
            -0.8,
        )
        self.assertEqual(result["status"], "WASPADA")
        self.assertFalse(result["exit"])


if __name__ == "__main__":
    unittest.main()
