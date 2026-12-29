import unittest

from sim_bot import (
    V36_BIG_ENTRY_IDR,
    V36_LEARNING_ENTRY_IDR,
    v36_entry_assessment,
    v36_is_top10_1h_mover,
)


class V36Top10MoverTests(unittest.TestCase):
    def test_only_top_ten_one_hour_movers_are_eligible(self):
        self.assertTrue(v36_is_top10_1h_mover({"mover_1h_rank": 1}))
        self.assertTrue(v36_is_top10_1h_mover({"mover_1h_rank": 10}))
        self.assertFalse(v36_is_top10_1h_mover({"mover_1h_rank": 11}))
        self.assertFalse(v36_is_top10_1h_mover({"mover_1h_rank": None}))

    def test_small_history_uses_one_hundred_billion_learning_size(self):
        result = v36_entry_assessment(
            {"closed_trades": 8, "wins": 6, "win_rate_pct": 75,
             "profit_factor": 2.0, "expectancy_pct": 0.8},
            {"closed_trades": 5, "win_rate_pct": 80,
             "profit_factor": 2.5, "expectancy_pct": 0.9},
        )
        self.assertEqual(result["tier"], "LEARNING")
        self.assertEqual(result["entry_idr"], V36_LEARNING_ENTRY_IDR)

    def test_proven_coin_and_method_get_ten_trillion(self):
        stats = {"closed_trades": 40, "wins": 30, "win_rate_pct": 75,
                 "profit_factor": 2.1, "expectancy_pct": 0.65}
        method = {"closed_trades": 20, "wins": 15, "win_rate_pct": 75,
                  "profit_factor": 1.8, "expectancy_pct": 0.5}
        result = v36_entry_assessment(stats, method)
        self.assertEqual(result["tier"], "PROVEN")
        self.assertEqual(result["entry_idr"], V36_BIG_ENTRY_IDR)

    def test_mature_but_weak_history_is_blocked_not_upgraded(self):
        stats = {"closed_trades": 40, "wins": 19, "win_rate_pct": 47.5,
                 "profit_factor": 0.9, "expectancy_pct": -0.1}
        method = {"closed_trades": 20, "wins": 12, "win_rate_pct": 60,
                  "profit_factor": 1.2, "expectancy_pct": 0.1}
        result = v36_entry_assessment(stats, method)
        self.assertEqual(result["tier"], "BLOCKED")
        self.assertEqual(result["entry_idr"], 0)


if __name__ == "__main__":
    unittest.main()
