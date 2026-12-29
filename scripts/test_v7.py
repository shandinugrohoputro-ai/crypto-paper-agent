import sys
import unittest
from unittest.mock import patch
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
            "buy_pressure_pct": 62, "buy_pressure_change_pct": 2.0, "v24_whale_flow_score": 90, "v26_quote_acceleration_3x5m": 1.6, "v24_pre_mover_candidate": True, "return_15m_pct": 0.8,
            "return_30m_pct": 1.4, "rsi_5m": 58, "rsi_15m": 56,
            "v17_score": 88, "v17_entry_ready": True,
            "v38_orderbook_confirmed": True, "v38_news_sentiment_score": 0,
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
        self.assertEqual(wallet["initial_cash_usd"],54.26);self.assertEqual(wallet["initial_cash_idr"],976680)
        self.assertEqual(wallet["positions"],[]);self.assertEqual(wallet["trades"],[]);self.assertEqual(wallet["agent_version"],"36.0")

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

    def test_v21_global_performance_is_telemetry_not_a_global_entry_block(self):
        bad = [{"pnl_idr": -100, "pnl_pct": -0.5} for _ in range(30)]
        blocked, metrics = sim_bot.global_expectancy_gate({"trades": bad})
        self.assertFalse(blocked)
        self.assertEqual(metrics["profit_factor"], 0.0)

    def test_v29_caps_positions_and_uses_conservative_default_slot_budget(self):
        # Standard-quality entries use 0.50% of the paper capital.
        wallet = {"initial_cash_idr": 6000000, "cash_idr": 6000000, "positions": [], "trades": []}
        signals = []
        for symbol in ("AAAUSDT", "BBBUSDT", "CCCUSDT"):
            signals.append(self.strong_signal() | {
                "symbol": symbol, "price_usdt": 1.0, "price_idr": 16000.0,
                "score": 90, "strategy": "MOMENTUM", "mover_1h_rank": 999, "mover_24h_rank": 999,
                "ai_future_top10_1h_probability": 0.25, "ai_future_top10_1h_samples": 60,
                "ai_future_top20_24h_probability": 0.30, "ai_future_top20_24h_samples": 60,
            })
        with patch.object(sim_bot, "FIXED_ENTRY_ALLOCATION_IDR", 0), patch.object(sim_bot, "CASH_RESERVE_IDR", 100000), patch.object(sim_bot, "V36_LEARNING_ENTRY_IDR", 30000), patch.object(sim_bot, "V34_FIXED_SL_PCT", 0.01):
            sim_bot.open_positions(wallet, signals, 16000, {}, set())
        self.assertEqual(len(wallet["positions"]), 3)
        self.assertAlmostEqual(wallet["cash_idr"], 100000, delta=1)
        for position in wallet["positions"]:
            self.assertAlmostEqual(position["allocation_idr"], 1966666.67, delta=1)

    def test_v29_highest_confluence_can_size_above_one_billion(self):
        wallet = {"initial_cash_idr": 112000000000, "cash_idr": 112000000000, "positions": [], "trades": []}
        signal = self.strong_signal() | {
            "symbol": "AAAUSDT", "price_usdt": 1.0, "price_idr": 16000.0,
            "score": 95, "v24_whale_flow_score": 90, "mover_1h_rank": 999, "mover_24h_rank": 999,
            "ai_future_top10_1h_probability": 0.35, "ai_future_top10_1h_samples": 60,
            "ai_future_top20_24h_probability": 0.40, "ai_future_top20_24h_samples": 60,
            "ai_technical_probability_15m": 0.70, "strategy": "MOMENTUM",
        }
        with patch.object(sim_bot, "FIXED_ENTRY_ALLOCATION_IDR", 0), patch.object(sim_bot, "CASH_RESERVE_IDR", 100000), patch.object(sim_bot, "V36_LEARNING_ENTRY_IDR", 1400000000):
            sim_bot.open_positions(wallet, [signal], 16000, {}, set())
        self.assertEqual(len(wallet["positions"]), 1)
        self.assertAlmostEqual(wallet["positions"][0]["allocation_idr"], 111999900000, delta=1000)

    def test_v21_ai_observations_track_all_scanned_symbols(self):
        signals = [self.strong_signal() | {
            "symbol": f"COIN{i}USDT", "price_usdt": 1.0, "score": 100-i, "rvol": 2.0,
        } for i in range(35)]
        previous = {"market_learning": {"pending": [], "samples": []}}
        with patch.object(sim_bot, "LEARNING_SYMBOL_LIMIT", 150), \
             patch.object(sim_bot, "load", return_value=previous), \
             patch.object(sim_bot, "save"):
            market = sim_bot.collect_learning_observations(signals)
        self.assertEqual(len(market["tracked_symbols"]), 35)
        self.assertEqual(set(market["tracked_symbols"]), {x["symbol"] for x in signals})


if __name__=="__main__":
    unittest.main()
