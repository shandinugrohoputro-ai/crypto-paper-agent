import unittest

from sim_bot import v34_position_risk_assessment, wilson_lower_bound_pct


class V35TakeshiRiskTests(unittest.TestCase):
    def test_wilson_lower_bound_is_below_observed_rate(self):
        lower = wilson_lower_bound_pct(6, 12)
        self.assertIsNotNone(lower)
        self.assertLess(lower, 50.0)

    def test_exit_requires_coin_history_and_live_weakness(self):
        result = v34_position_risk_assessment(
            {"closed_trades": 20, "wins": 7, "win_rate_pct": 35,
             "profit_factor": 0.55, "expectancy_pct": -0.45},
            {"closed_trades": 10, "profit_factor": 0.7, "expectancy_pct": -0.2},
            {"trend_5m": "BEARISH", "trend_15m": "BEARISH", "v17_score": 30},
            -0.8,
        )
        self.assertEqual(result["status"], "EXIT")
        self.assertTrue(result["exit"])
        self.assertEqual(result["confidence"], "MEDIUM")

    def test_low_win_rate_alone_never_forces_exit(self):
        result = v34_position_risk_assessment(
            {"closed_trades": 20, "wins": 7, "win_rate_pct": 35,
             "profit_factor": 1.2, "expectancy_pct": 0.15},
            {},
            {"trend_5m": "BULLISH", "trend_15m": "BULLISH", "v17_score": 75},
            -1.0,
        )
        self.assertFalse(result["exit"])
        self.assertNotEqual(result["status"], "EXIT")

    def test_method_weakness_alone_is_not_an_exit(self):
        result = v34_position_risk_assessment(
            {"closed_trades": 3, "wins": 1, "win_rate_pct": 33,
             "profit_factor": 0.5, "expectancy_pct": -0.5},
            {"closed_trades": 12, "win_rate_pct": 30,
             "profit_factor": 0.4, "expectancy_pct": -0.5},
            {"trend_5m": "BEARISH", "trend_15m": "BEARISH", "v17_score": 20},
            -2.0,
        )
        self.assertEqual(result["status"], "DATA TERBATAS")
        self.assertFalse(result["exit"])

    def test_weak_coin_with_healthy_live_structure_is_warning(self):
        result = v34_position_risk_assessment(
            {"closed_trades": 15, "wins": 6, "win_rate_pct": 40,
             "profit_factor": 0.7, "expectancy_pct": -0.3},
            {},
            {"trend_5m": "BULLISH", "trend_15m": "BULLISH", "v17_score": 70},
            -0.8,
        )
        self.assertEqual(result["status"], "WASPADA")
        self.assertFalse(result["exit"])


if __name__ == "__main__":
    unittest.main()
