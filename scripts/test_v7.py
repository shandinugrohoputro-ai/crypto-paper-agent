import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_bot


class V10AdaptiveLearningTests(unittest.TestCase):
    def strong_signal(self):
        return {
            "symbol": "ABCUSDT",
            "status": "SETUP KUAT",
            "momentum_score": 90,
            "rvol": 2.0,
            "trend_1h": "BULLISH",
            "buy_pressure_pct": 62,
            "return_15m_pct": 0.8,
            "return_30m_pct": 1.4,
        }

    def test_only_confirmed_strong_pump_is_buyable(self):
        self.assertTrue(sim_bot.entry_quality_ok(self.strong_signal()))
        weak = self.strong_signal()
        weak["rvol"] = 1.1
        self.assertFalse(sim_bot.entry_quality_ok(weak))
        bearish = self.strong_signal()
        bearish["trend_1h"] = "BEARISH"
        self.assertFalse(sim_bot.entry_quality_ok(bearish))
        rebound = self.strong_signal()
        rebound["status"] = "SETUP REBOUND"
        rebound["rebound_confirmed"] = True
        rebound["rebound_score"] = 82
        self.assertTrue(sim_bot.entry_quality_ok(rebound))
        bearish_rebound = dict(rebound)
        bearish_rebound["rebound_confirmed"] = False
        self.assertFalse(sim_bot.entry_quality_ok(bearish_rebound))

    def test_weak_momentum_starts_10m_timer(self):
        wallet = {"positions": [{
            "symbol": "ABCUSDT",
            "entry_price_usdt": 1.0,
            "last_price_usdt": 1.1,
            "momentum_weak_since": None,
        }], "trades": []}
        closed = sim_bot.apply_momentum_timeout(
            wallet, [{"symbol": "ABCUSDT", "status": "WATCH"}], 16000, {"ABCUSDT": 1.1}
        )
        self.assertFalse(closed)
        self.assertEqual(len(wallet["positions"]), 1)
        self.assertIsNotNone(wallet["positions"][0]["momentum_weak_since"])

    def test_weak_momentum_closes_after_10_minutes(self):
        weak_since = (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()
        wallet = {"positions": [{
            "symbol": "ABCUSDT",
            "entry_price_usdt": 1.0,
            "last_price_usdt": 0.9,
            "entry_total_idr": 100000,
            "quantity": 1,
            "opened_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
            "momentum_weak_since": weak_since,
        }], "trades": [], "cash_idr": 0}
        closed = sim_bot.apply_momentum_timeout(
            wallet, [{"symbol": "ABCUSDT", "status": "WATCH"}], 16000, {"ABCUSDT": 0.9}
        )
        self.assertIn("ABCUSDT", closed)
        self.assertEqual(wallet["positions"], [])
        self.assertEqual(wallet["trades"][-1]["exit_reason"], "MOMENTUM_WEAK_TIMEOUT")

    def test_strong_signal_resets_weak_timer(self):
        wallet = {"positions": [{
            "symbol": "ABCUSDT",
            "entry_price_usdt": 1.0,
            "momentum_weak_since": (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat(),
        }], "trades": []}
        closed = sim_bot.apply_momentum_timeout(
            wallet, [self.strong_signal()], 16000, {"ABCUSDT": 1.0}
        )
        self.assertFalse(closed)
        self.assertIsNone(wallet["positions"][0]["momentum_weak_since"])
        self.assertEqual(wallet["positions"][0]["momentum_state"], "STRONG")

    def test_coin_learning_filters_only_after_ten_bad_closed_trades(self):
        wallet = {"trades": [
            {"symbol": "ABCUSDT", "pnl_idr": -100, "pnl_pct": -1.0, "closed_at": "2026-12-25T10:00:00+07:00"}
            for _ in range(10)
        ]}
        signal = self.strong_signal()
        sim_bot.apply_symbol_learning([signal], wallet)
        self.assertTrue(signal["learning_blocked"])
        self.assertFalse(sim_bot.entry_quality_ok(signal))

        early_wallet = {"trades": wallet["trades"][:9]}
        early_signal = self.strong_signal()
        sim_bot.apply_symbol_learning([early_signal], early_wallet)
        self.assertFalse(early_signal["learning_blocked"])
        self.assertTrue(sim_bot.entry_quality_ok(early_signal))

    def test_coin_learning_reports_win_rate_from_closed_trades(self):
        wallet = {"trades": [
            {"symbol": "TESTUSDT", "pnl_idr": 100, "pnl_pct": 1.0, "closed_at": "2026-12-25T10:00:00+07:00"},
            {"symbol": "TESTUSDT", "pnl_idr": -50, "pnl_pct": -0.5, "closed_at": "2026-12-25T11:00:00+07:00"},
        ], "positions": []}
        report = sim_bot.learning_report(wallet)
        self.assertEqual(report["symbol_performance"]["TESTUSDT"]["closed_trades"], 2)
        self.assertEqual(report["symbol_performance"]["TESTUSDT"]["win_rate_pct"], 50.0)

    def test_wallet_factory_starts_with_one_thousand_usd(self):
        wallet = sim_bot.default_wallet(18000)
        self.assertEqual(wallet["initial_cash_usd"], 1000)
        self.assertEqual(wallet["initial_cash_idr"], 18000000)
        self.assertEqual(wallet["positions"], [])
        self.assertEqual(wallet["trades"], [])
        self.assertEqual(wallet["agent_version"], "10.0")


if __name__ == "__main__":
    unittest.main()
