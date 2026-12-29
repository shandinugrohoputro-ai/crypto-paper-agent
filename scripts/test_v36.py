import unittest
from unittest.mock import patch

import sim_bot
from sim_bot import (
    close_position,
    learning_report,
    V36_BIG_ENTRY_IDR,
    V36_LEARNING_ENTRY_IDR,
    v36_entry_assessment,
    v36_is_top10_1h_mover,
    v38_is_priority_mover,
    v38_orderbook_is_confirmed,
)


class V38MoverIntelligenceTests(unittest.TestCase):
    def test_only_top_three_1h_or_top_five_24h_are_priority(self):
        self.assertTrue(v38_is_priority_mover({"mover_1h_rank": 1, "mover_24h_rank": 20}))
        self.assertTrue(v38_is_priority_mover({"mover_1h_rank": 4, "mover_24h_rank": 5}))
        self.assertFalse(v38_is_priority_mover({"mover_1h_rank": 4, "mover_24h_rank": 6}))
        self.assertFalse(v38_is_priority_mover({"mover_1h_rank": 11, "mover_24h_rank": None}))

    def test_orderbook_requires_spread_depth_and_aggressive_buy(self):
        self.assertTrue(v38_orderbook_is_confirmed(0.2, 55, 56))
        self.assertFalse(v38_orderbook_is_confirmed(0.5, 55, 56))
        self.assertFalse(v38_orderbook_is_confirmed(0.2, 49, 56))
        self.assertFalse(v38_orderbook_is_confirmed(0.2, 55, 48))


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

    def test_top10_scan_appearance_count_is_persisted(self):
        signals = [
            {"symbol": f"COIN{i}USDT", "price_usdt": 1.0,
             "return_1h_pct": 20-i, "change_24h_pct": 5-i,
             "score": 90-i, "rvol": 2.0}
            for i in range(12)
        ]
        previous = {"market_learning": {"pending": [], "samples": [], "mover_history": [], "top10_1h_stats": {}}}
        with patch.object(sim_bot, "load", return_value=previous), patch.object(sim_bot, "save"):
            market = sim_bot.collect_learning_observations(signals)
        self.assertEqual(market["top10_1h_stats"]["COIN0USDT"]["top10_1h_appearances"], 1)
        self.assertNotIn("COIN10USDT", market["top10_1h_stats"])
        self.assertEqual(signals[0]["mover_1h_rank"], 1)

    def test_closed_top10_mover_trade_contributes_to_per_coin_wr(self):
        wallet = {"cash_idr": 0, "positions": [], "trades": []}
        position = {
            "symbol": "AAAUSDT", "quantity": 1.0, "opened_at": "2026-12-29T09:00:00+07:00",
            "entry_price_usdt": 1.0, "entry_total_idr": 16000.0,
            "strategy": "TECHNICAL_MOMENTUM", "entry_path": "TECHNICAL",
            "v36_trade": True, "v36_entry_tier": "LEARNING",
            "v36_entry_mover_1h_rank": 2, "v36_entry_top10_1h_appearances": 4,
        }
        close_position(wallet, position, 1.02, 16000, "TEST_TP")
        stats = learning_report(wallet)["symbol_performance"]["AAAUSDT"]["top10_1h_mover_performance"]
        self.assertEqual(stats["closed_trades"], 1)
        self.assertEqual(stats["wins"], 1)
        self.assertEqual(stats["win_rate_pct"], 100.0)

    def test_mature_weak_coin_is_blocked_even_if_method_sample_is_small(self):
        stats = {"closed_trades": 40, "wins": 15, "win_rate_pct": 37.5,
                 "profit_factor": 0.7, "expectancy_pct": -0.4}
        method = {"closed_trades": 3, "win_rate_pct": 66.7,
                  "profit_factor": 1.5, "expectancy_pct": 0.3}
        result = v36_entry_assessment(stats, method)
        self.assertEqual(result["tier"], "BLOCKED")
        self.assertEqual(result["entry_idr"], 0)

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
