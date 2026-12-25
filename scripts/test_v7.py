import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_bot


class V13AIMomentumTests(unittest.TestCase):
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
            "rsi_5m": 58,
        }

    def test_configured_momentum_gate_accepts_confirmed_setup_not_rebound(self):
        self.assertTrue(sim_bot.entry_quality_ok(self.strong_signal()))
        original_min_score = sim_bot.MIN_SCORE
        sim_bot.MIN_SCORE = 68  # Match the production GitHub Actions configuration.
        live_cyber = {
            "status": "SETUP KUAT", "momentum_score": 68, "trend_1h": "BULLISH",
            "rvol": 2.05, "buy_pressure_pct": 97.7,
            "return_15m_pct": 0.621, "return_30m_pct": 0.621, "rsi_5m": 60,
        }
        self.assertTrue(sim_bot.entry_quality_ok(live_cyber))
        sim_bot.MIN_SCORE = original_min_score
        weak = self.strong_signal()
        weak["rvol"] = 0.57
        self.assertFalse(sim_bot.entry_quality_ok(weak))
        bearish = self.strong_signal()
        bearish["trend_1h"] = "BEARISH"
        self.assertFalse(sim_bot.entry_quality_ok(bearish))
        rebound = self.strong_signal()
        rebound["status"] = "SETUP REBOUND"
        rebound["rebound_confirmed"] = True
        rebound["rebound_score"] = 95
        self.assertTrue(sim_bot.entry_quality_ok(rebound))
        low_buy_pressure = self.strong_signal()
        low_buy_pressure["buy_pressure_pct"] = 49
        self.assertFalse(sim_bot.entry_quality_ok(low_buy_pressure))
        overextended = self.strong_signal()
        overextended["return_15m_pct"] = 3.2
        self.assertFalse(sim_bot.entry_quality_ok(overextended))
        low_volume = self.strong_signal()
        low_volume["rvol"] = 0.57
        self.assertFalse(sim_bot.entry_quality_ok(low_volume))

    def test_fee_sized_small_loss_does_not_start_negative_timer(self):
        wallet = {"positions": [{
            "symbol": "ABCUSDT", "entry_price_usdt": 1.0, "last_price_usdt": 1.0,
            "entry_total_idr": 16080, "quantity": 1,
            "opened_at": datetime.now(timezone.utc).isoformat(),
            "negative_since": None, "momentum_weak_since": None,
        }], "trades": [], "cash_idr": 0}
        sim_bot.apply_momentum_timeout(
            wallet, [{"symbol": "ABCUSDT", "status": "SETUP KUAT",
                      "momentum_score": 90, "rvol": 2, "trend_1h": "BULLISH",
                      "buy_pressure_pct": 65, "return_15m_pct": 0.8,
                      "return_30m_pct": 1.2}], 16000, {"ABCUSDT": 1.0}
        )
        self.assertIsNone(wallet["positions"][0]["negative_since"])
        self.assertEqual(len(wallet["positions"]), 1)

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
            "last_price_usdt": 1.1,
            "entry_total_idr": 10000,
            "quantity": 1,
            "opened_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
            "momentum_weak_since": weak_since,
        }], "trades": [], "cash_idr": 0}
        closed = sim_bot.apply_momentum_timeout(
            wallet, [{"symbol": "ABCUSDT", "status": "WATCH"}], 16000, {"ABCUSDT": 1.1}
        )
        self.assertIn("ABCUSDT", closed)
        self.assertEqual(wallet["positions"], [])
        self.assertEqual(wallet["trades"][-1]["exit_reason"], "MOMENTUM_WEAK_PROFIT_LOCK")

    def test_weak_momentum_does_not_force_close_a_losing_position(self):
        weak_since = (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()
        wallet = {"positions": [{
            "symbol": "ABCUSDT", "entry_price_usdt": 1.0, "last_price_usdt": 0.995,
            "entry_total_idr": 16000, "quantity": 1,
            "opened_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
            "momentum_weak_since": weak_since, "negative_since": None,
        }], "trades": [], "cash_idr": 0}
        closed = sim_bot.apply_momentum_timeout(
            wallet, [{"symbol": "ABCUSDT", "status": "WATCH"}], 16000, {"ABCUSDT": 0.995}
        )
        self.assertNotIn("ABCUSDT", closed)
        self.assertEqual(len(wallet["positions"]), 1)
        self.assertEqual(wallet["positions"][0]["momentum_state"], "WEAK - LOSS TIMER / STOP LOSS ACTIVE")

    def test_continuous_net_negative_closes_after_15_minutes(self):
        negative_since = (datetime.now(timezone.utc) - timedelta(minutes=16)).isoformat()
        wallet = {"positions": [{
            "symbol": "ABCUSDT", "entry_price_usdt": 1.0, "last_price_usdt": 0.9,
            "entry_total_idr": 100000, "quantity": 1,
            "opened_at": (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat(),
            "negative_since": negative_since, "momentum_weak_since": None,
        }], "trades": [], "cash_idr": 0}
        closed = sim_bot.apply_momentum_timeout(
            wallet, [{"symbol": "ABCUSDT", "status": "WATCH"}], 16000, {"ABCUSDT": 0.9}
        )
        self.assertIn("ABCUSDT", closed)
        self.assertEqual(wallet["positions"], [])
        self.assertEqual(wallet["trades"][-1]["exit_reason"], "CONTINUOUS_NEGATIVE_15M")

    def test_positive_net_pnl_resets_negative_timer(self):
        wallet = {"positions": [{
            "symbol": "ABCUSDT", "entry_price_usdt": 1.0, "last_price_usdt": 1.1,
            "entry_total_idr": 10000, "quantity": 1,
            "opened_at": datetime.now(timezone.utc).isoformat(),
            "negative_since": (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat(),
            "momentum_weak_since": None,
        }], "trades": [], "cash_idr": 0}
        sim_bot.apply_momentum_timeout(
            wallet, [{"symbol": "ABCUSDT", "status": "WATCH"}], 16000, {"ABCUSDT": 1.1}
        )
        self.assertIsNone(wallet["positions"][0]["negative_since"])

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

    def test_ai_model_stays_cold_until_twenty_completed_trades(self):
        model = sim_bot.ai_training_model({"trades": []})
        self.assertEqual(model["status"], "COLD_START")
        self.assertEqual(model["samples"], 0)

    def test_ai_model_trains_on_completed_trade_features(self):
        trades = []
        for i in range(24):
            trades.append({
                "pnl_pct": 1.0 if i % 2 == 0 else -0.5,
                "entry_features": {
                    "momentum_score": 90 if i % 2 == 0 else 55,
                    "rvol": 2.0 if i % 2 == 0 else 0.8,
                    "buy_pressure_pct": 65 if i % 2 == 0 else 42,
                    "return_15m_pct": 0.8 if i % 2 == 0 else -0.4,
                    "return_30m_pct": 1.2 if i % 2 == 0 else -0.8,
                },
            })
        model = sim_bot.ai_training_model({"trades": trades})
        self.assertEqual(model["status"], "TRAINED")
        self.assertEqual(model["samples"], 24)

    def test_pattern_ai_learns_per_coin_from_forward_market_labels(self):
        signal = self.strong_signal()
        features = sim_bot.learning_features(signal)
        samples = [
            {"symbol": "ABCUSDT", "horizon_minutes": 15, "features": features, "label_bullish": i % 2}
            for i in range(12)
        ]
        prediction = sim_bot.predict_pattern_probability(samples, signal, 15)
        self.assertEqual(prediction["status"], "READY")
        self.assertEqual(prediction["source"], "PER_COIN")
        self.assertIsNotNone(prediction["probability"])
        self.assertGreaterEqual(prediction["probability"], 0)
        self.assertLessEqual(prediction["probability"], 1)

    def test_learning_features_capture_multiple_market_dimensions(self):
        features = sim_bot.learning_features(self.strong_signal() | {
            "rebound_score": 80, "buy_pressure_change_pct": 4.5,
            "change_7d_pct": 3.2, "change_30d_pct": 8.1,
            "distance_from_24h_low_pct": 2.0, "range_12_candles_pct": 1.1,
            "quote_volume_build_ratio": 1.4, "rebound_confirmed": True,
            "reasons": ["Breakout high 20 candle"],
        })
        self.assertIn("buy_pressure_change_pct", features)
        self.assertEqual(features["rebound_confirmed"], 1)
        self.assertEqual(features["is_breakout"], 1)
        self.assertGreaterEqual(len(features), 15)

    def test_wallet_factory_starts_with_one_hundred_thousand_usd(self):
        wallet = sim_bot.default_wallet(18000)
        self.assertEqual(wallet["initial_cash_usd"], 100000)
        self.assertEqual(wallet["initial_cash_idr"], 1800000000)
        self.assertEqual(wallet["positions"], [])
        self.assertEqual(wallet["trades"], [])
        self.assertEqual(wallet["agent_version"], "16.0")


if __name__ == "__main__":
    unittest.main()
