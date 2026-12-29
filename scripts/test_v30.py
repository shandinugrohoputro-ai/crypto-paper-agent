import unittest
from unittest.mock import patch
import sim_bot


class V30RiskOffSelectivePremoverTests(unittest.TestCase):
    def strong_risk_off_signal(self):
        return {
            "symbol": "RECOVERUSDT",
            "v24_pre_mover_candidate": True,
            "v24_whale_flow_score": 92,
            "buy_pressure_pct": 70,
            "buy_pressure_change_pct": 3.5,
            "v26_quote_acceleration_3x5m": 1.8,
            "market_risk_off": True,
            "learning_blocked": False,
            "premover_learning_blocked": False,
            "trend_1h": "BEARISH",
            "trend_15m": "BEARISH",
            "trend_5m": "BULLISH",
            "trigger_5m_confirmed": True,
            "rsi_5m": 55,
            "return_15m_pct": 0.2,
            "return_1h_pct": 0.5,
            "change_24h_pct": 4.0,
            "volume_ratio_15m": 0.8,
            "price_usdt": 1.0,
            "price_idr": 16000.0,
            "score": 90,
            "momentum_score": 80,
            "rebound_score": 70,
            "strategy": "MOMENTUM",
            "rvol": 1.0,
        }

    def test_exception_requires_extreme_flow_and_confirmed_5m_recovery(self):
        signal = self.strong_risk_off_signal()
        self.assertTrue(sim_bot.v30_risk_off_premover_exception(signal))
        self.assertTrue(sim_bot.v24_pre_mover_entry_ok(signal))
        self.assertTrue(signal["v30_risk_off_exception_eligible"])
        self.assertFalse(sim_bot.v26_technical_entry_ok(signal))

    def test_exception_rejects_weak_flow_or_missing_5m_confirmation(self):
        signal = self.strong_risk_off_signal()
        signal["buy_pressure_pct"] = 58
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))
        signal = self.strong_risk_off_signal()
        signal["trigger_5m_confirmed"] = False
        signal["trend_5m"] = "NEUTRAL"
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))
        signal = self.strong_risk_off_signal()
        signal["trend_5m"] = "BEARISH"
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))

    def test_exception_never_bypasses_coin_learning_block(self):
        signal = self.strong_risk_off_signal()
        signal["learning_blocked"] = True
        self.assertFalse(sim_bot.v30_risk_off_premover_exception(signal))
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))

    def test_v31_risk_off_entry_uses_035_percent_position_size(self):
        wallet = {
            "initial_cash_idr": 112000000000,
            "cash_idr": 112000000000,
            "positions": [],
            "trades": [],
        }
        signal = self.strong_risk_off_signal() | {"mover_1h_rank": 999, "mover_24h_rank": 999, "ai_future_top10_1h_probability": 0.28, "ai_future_top10_1h_samples": 60, "ai_future_top20_24h_probability": 0.31, "ai_future_top20_24h_samples": 60, "v38_orderbook_confirmed": True, "v38_news_sentiment_score": 0}
        with patch.object(sim_bot, "FIXED_ENTRY_ALLOCATION_IDR", 0), patch.object(sim_bot, "CASH_RESERVE_IDR", 100000), patch.object(sim_bot, "V36_LEARNING_ENTRY_IDR", 10000000000):
            sim_bot.open_positions(wallet, [signal], 16000, {}, set())
        self.assertEqual(len(wallet["positions"]), 1)
        self.assertTrue(wallet["positions"][0]["risk_off_entry"])
        self.assertAlmostEqual(
            wallet["positions"][0]["allocation_idr"], 111999900000, delta=1000
        )


if __name__ == "__main__":
    unittest.main()
