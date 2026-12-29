import unittest
from unittest.mock import patch
import sim_bot


class V31BalancedMomentumTests(unittest.TestCase):
    def recovery_signal(self):
        return {
            "symbol": "RECOVERUSDT",
            "v24_pre_mover_candidate": True,
            "v24_whale_flow_score": 84,
            "buy_pressure_pct": 64,
            "buy_pressure_change_pct": 1.6,
            "v26_quote_acceleration_3x5m": 1.35,
            "market_risk_off": True,
            "learning_blocked": False,
            "premover_learning_blocked": False,
            "trend_1h": "BEARISH",
            "trend_15m": "BEARISH",
            "trend_5m": "BULLISH",
            "trigger_5m_confirmed": True,
            "rsi_5m": 59,
            "return_15m_pct": 0.7,
            "return_1h_pct": 0.5,
            "change_24h_pct": 4.0,
            "volume_ratio_15m": 0.7,
            "price_usdt": 1.0,
            "price_idr": 16000.0,
            "score": 82,
            "v17_score": 62,
            "momentum_score": 80,
            "rebound_score": 70,
            "strategy": "MOMENTUM",
            "rvol": 1.0,
        }

    def test_balanced_recovery_passes_during_btc_risk_off(self):
        signal = self.recovery_signal()
        self.assertTrue(sim_bot.v31_risk_off_recovery_eligible(signal))
        self.assertTrue(sim_bot.v24_pre_mover_entry_ok(signal))
        self.assertTrue(sim_bot.v26_technical_entry_ok(signal))
        self.assertTrue(signal["v31_risk_off_recovery_eligible"])

    def test_recovery_still_rejects_weak_flow(self):
        signal = self.recovery_signal()
        signal["buy_pressure_pct"] = 58
        self.assertFalse(sim_bot.v31_risk_off_recovery_eligible(signal))
        self.assertFalse(sim_bot.v24_pre_mover_entry_ok(signal))

    def test_recovery_still_rejects_falling_knife_and_learning_block(self):
        signal = self.recovery_signal()
        signal["rsi_5m"] = 24
        self.assertFalse(sim_bot.v31_risk_off_recovery_eligible(signal))
        signal = self.recovery_signal()
        signal["learning_blocked"] = True
        self.assertFalse(sim_bot.v31_risk_off_recovery_eligible(signal))

    def test_recovery_rejects_bearish_5m_and_15m_together(self):
        signal = self.recovery_signal()
        signal["trend_5m"] = "BEARISH"
        signal["trend_15m"] = "BEARISH"
        self.assertFalse(sim_bot.v31_risk_off_recovery_eligible(signal))

    def test_risk_off_position_size_is_035_percent(self):
        wallet = {
            "initial_cash_idr": 112000000000,
            "cash_idr": 112000000000,
            "positions": [],
            "trades": [],
        }
        signal = self.recovery_signal() | {"mover_1h_rank": 999, "mover_24h_rank": 999, "ai_future_top10_1h_probability": 0.28, "ai_future_top10_1h_samples": 60, "ai_future_top20_24h_probability": 0.31, "ai_future_top20_24h_samples": 60, "v38_orderbook_confirmed": True, "v38_news_sentiment_score": 0}
        with patch.object(sim_bot, "FIXED_ENTRY_ALLOCATION_IDR", 0), patch.object(sim_bot, "CASH_RESERVE_IDR", 100000), patch.object(sim_bot, "V36_LEARNING_ENTRY_IDR", 10000000000):
            sim_bot.open_positions(wallet, [signal], 16000, {}, set())
        self.assertEqual(len(wallet["positions"]), 1)
        self.assertTrue(wallet["positions"][0]["risk_off_entry"])
        self.assertAlmostEqual(
            wallet["positions"][0]["allocation_idr"], 111999900000, delta=1000
        )


if __name__ == "__main__":
    unittest.main()
