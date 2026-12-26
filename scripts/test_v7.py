import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_bot


class V17StrategyTests(unittest.TestCase):
    def strong_signal(self):
        return {
            "symbol": "ABCUSDT", "status": "SETUP KUAT", "momentum_score": 90,
            "rebound_score": 80, "rvol": 2.0, "trend_1h": "BULLISH",
            "trend_15m": "BULLISH", "trend_5m": "BULLISH",
            "buy_pressure_pct": 62, "return_15m_pct": 0.8,
            "return_30m_pct": 1.4, "rsi_5m": 58, "rsi_15m": 56,
            "v17_score": 88, "v17_entry_ready": True,
            "trigger_5m_confirmed": True, "volume_ratio_15m": 1.3,
        }

    def test_entry_gate_requires_mtf_and_5m_confirmation(self):
        self.assertTrue(sim_bot.entry_quality_ok(self.strong_signal()))
        weak = self.strong_signal() | {"trigger_5m_confirmed": False}
        self.assertFalse(sim_bot.entry_quality_ok(weak))
        bearish = self.strong_signal() | {"trend_1h": "BEARISH"}
        self.assertFalse(sim_bot.entry_quality_ok(bearish))
        low_score = self.strong_signal() | {"v17_score": 55}
        self.assertFalse(sim_bot.entry_quality_ok(low_score))

    def test_no_fixed_negative_timer_exit(self):
        wallet = {"positions": [{
            "symbol": "ABCUSDT", "entry_price_usdt": 1.0, "last_price_usdt": 0.9,
            "entry_total_idr": 100000, "quantity": 1,
            "opened_at": datetime.now(timezone.utc).isoformat(),
            "negative_since": (datetime.now(timezone.utc)-timedelta(hours=1)).isoformat(),
            "momentum_weak_since": (datetime.now(timezone.utc)-timedelta(hours=1)).isoformat(),
        }], "trades": [], "cash_idr": 0}
        closed=sim_bot.apply_momentum_timeout(wallet,[{"symbol":"ABCUSDT","trend_1h":"NEUTRAL","trend_15m":"NEUTRAL","v17_score":55,"ema20_15m":0.8}],16000,{"ABCUSDT":0.9})
        self.assertFalse(closed)
        self.assertEqual(len(wallet["positions"]),1)
        self.assertEqual(wallet["positions"][0]["momentum_state"],"TREND TERJAGA - HOLD")

    def test_structure_exit_requires_three_confirmed_scans(self):
        wallet={"positions":[{"symbol":"ABCUSDT","entry_price_usdt":1.0,"last_price_usdt":0.96,"entry_total_idr":16000,"quantity":1,"opened_at":datetime.now(timezone.utc).isoformat(),"structure_break_count":0}],"trades":[],"cash_idr":0}
        signal={"symbol":"ABCUSDT","trend_1h":"BEARISH","trend_15m":"BEARISH","ema20_15m":0.98,"v17_score":20}
        for _ in range(2):
            closed=sim_bot.apply_momentum_timeout(wallet,[signal],16000,{"ABCUSDT":0.96})
            self.assertFalse(closed)
            self.assertEqual(len(wallet["positions"]),1)
        closed=sim_bot.apply_momentum_timeout(wallet,[signal],16000,{"ABCUSDT":0.96})
        self.assertIn("ABCUSDT",closed)
        self.assertEqual(wallet["trades"][-1]["exit_reason"],"MTF_STRUCTURE_INVALIDATION")

    def test_learning_filter_only_after_fifteen_bad_closed_trades(self):
        wallet={"trades":[{"symbol":"ABCUSDT","pnl_idr":-100,"pnl_pct":-1.0,"closed_at":"2026-12-25T10:00:00+07:00"} for _ in range(15)]}
        signal=self.strong_signal();sim_bot.apply_symbol_learning([signal],wallet)
        self.assertTrue(signal["learning_blocked"]);self.assertFalse(sim_bot.entry_quality_ok(signal))
        early={"trades":wallet["trades"][:14]};signal2=self.strong_signal();sim_bot.apply_symbol_learning([signal2],early)
        self.assertFalse(signal2["learning_blocked"]);self.assertTrue(sim_bot.entry_quality_ok(signal2))

    def test_coin_learning_reports_closed_trade_win_rate(self):
        wallet={"trades":[{"symbol":"TESTUSDT","pnl_idr":100,"pnl_pct":1.0,"closed_at":"2026-12-25T10:00:00+07:00"},{"symbol":"TESTUSDT","pnl_idr":-50,"pnl_pct":-0.5,"closed_at":"2026-12-25T11:00:00+07:00"}],"positions":[]}
        report=sim_bot.learning_report(wallet)
        self.assertEqual(report["symbol_performance"]["TESTUSDT"]["closed_trades"],2)
        self.assertEqual(report["symbol_performance"]["TESTUSDT"]["win_rate_pct"],50.0)

    def test_ai_model_stays_cold_until_twenty_completed_trades(self):
        model=sim_bot.ai_training_model({"trades":[]})
        self.assertEqual(model["status"],"COLD_START");self.assertEqual(model["samples"],0)

    def test_ai_model_trains_on_completed_trade_features(self):
        trades=[]
        for i in range(24):
            trades.append({"pnl_pct":1.0 if i%2==0 else -0.5,"entry_features":{"momentum_score":90 if i%2==0 else 55,"rvol":2.0 if i%2==0 else 0.8,"buy_pressure_pct":65 if i%2==0 else 42,"return_15m_pct":0.8 if i%2==0 else -0.4,"return_30m_pct":1.2 if i%2==0 else -0.8}})
        model=sim_bot.ai_training_model({"trades":trades})
        self.assertEqual(model["status"],"TRAINED");self.assertEqual(model["samples"],24)

    def test_pattern_ai_learns_from_forward_market_labels(self):
        signal=self.strong_signal();features=sim_bot.learning_features(signal)
        samples=[{"symbol":"ABCUSDT","horizon_minutes":15,"features":features,"label_bullish":i%2} for i in range(12)]
        prediction=sim_bot.predict_pattern_probability(samples,signal,15)
        self.assertEqual(prediction["status"],"READY");self.assertEqual(prediction["source"],"PER_COIN")
        self.assertGreaterEqual(prediction["probability"],0);self.assertLessEqual(prediction["probability"],1)

    def test_learning_features_include_multitimeframe_dimensions(self):
        features=sim_bot.learning_features(self.strong_signal()|{"buy_pressure_change_pct":4.5,"change_7d_pct":3.2,"change_30d_pct":8.1,"distance_from_24h_low_pct":2.0,"range_12_candles_pct":1.1,"quote_volume_build_ratio":1.4,"rebound_confirmed":True,"reasons":["Breakout high 20 candle"]})
        self.assertIn("rsi_15m",features);self.assertIn("trend_15m_bullish",features);self.assertIn("v17_score",features)

    def test_wallet_factory_version(self):
        wallet=sim_bot.default_wallet(18000)
        self.assertEqual(wallet["initial_cash_usd"],100000);self.assertEqual(wallet["initial_cash_idr"],1800000000)
        self.assertEqual(wallet["positions"],[]);self.assertEqual(wallet["trades"],[]);self.assertEqual(wallet["agent_version"],"19.0")

    def test_v19_profit_factor_and_expectancy_metrics(self):
        rows = [
            {"pnl_idr": 200, "pnl_pct": 2.0},
            {"pnl_idr": 100, "pnl_pct": 1.0},
            {"pnl_idr": -100, "pnl_pct": -1.0},
        ]
        metrics = sim_bot.trade_performance_metrics(rows)
        self.assertEqual(metrics["profit_factor"], 3.0)
        self.assertEqual(metrics["expectancy_pct"], 0.667)
        self.assertEqual(metrics["avg_win_pct"], 1.5)
        self.assertEqual(metrics["avg_loss_pct"], -1.0)

    def test_v19_coin_filter_uses_profit_factor_and_minimum_trade_count(self):
        bad = [{"symbol": "ABCUSDT", "pnl_idr": -100, "pnl_pct": -1.0} for _ in range(15)]
        signal = self.strong_signal()
        sim_bot.apply_symbol_learning([signal], {"trades": bad})
        self.assertTrue(signal["learning_blocked"])
        early = self.strong_signal()
        sim_bot.apply_symbol_learning([early], {"trades": bad[:14]})
        self.assertFalse(early["learning_blocked"])

    def test_v19_ai_market_veto_requires_confidence_and_two_horizons(self):
        bearish = self.strong_signal() | {
            "ai_confidence": "MEDIUM", "ai_training_samples": 100,
            "ai_win_probability": 0.40, "ai_bullish_probability_30m": 0.44,
        }
        sim_bot.apply_ai_market_gate([bearish])
        self.assertTrue(bearish["ai_market_risk_blocked"])
        uncertain = self.strong_signal() | {
            "ai_confidence": "LOW", "ai_training_samples": 100,
            "ai_win_probability": 0.30, "ai_bullish_probability_30m": 0.30,
        }
        sim_bot.apply_ai_market_gate([uncertain])
        self.assertFalse(uncertain["ai_market_risk_blocked"])

    def test_v19_global_gate_pauses_new_entries_only_after_30_bad_trades(self):
        bad = [{"pnl_idr": -100, "pnl_pct": -0.5} for _ in range(30)]
        blocked, metrics = sim_bot.global_expectancy_gate({"trades": bad})
        self.assertTrue(blocked)
        self.assertEqual(metrics["profit_factor"], 0.0)
        blocked_early, _ = sim_bot.global_expectancy_gate({"trades": bad[:29]})
        self.assertFalse(blocked_early)


if __name__=="__main__":
    unittest.main()
