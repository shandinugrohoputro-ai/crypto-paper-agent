import unittest
from unittest.mock import patch
from datetime import datetime, timezone

import scripts.sim_bot as bot


BASE_MS = int(datetime(2026, 1, 1, 0, 1, tzinfo=timezone.utc).timestamp() * 1000)


def candle(open_ms, high, low):
    # Binance kline fields used by the risk manager: open time, ..., high, low.
    return [open_ms, "100", str(high), str(low), "100", "1"]


class RiskManagerTests(unittest.TestCase):
    def setUp(self):
        self.position = {
            "symbol": "ABCUSDT",
            "opened_at": "2026-01-01T00:00:05+00:00",
            "entry_price_usdt": 100.0,
            "stop_loss_usdt": 96.0,
            "take_profit_usdt": 108.0,
        }
        # First candle is completed; second is the currently-forming candle.
        self.forming = candle(BASE_MS + 60_000, 120, 80)

    def trigger(self, high, low, current=100.0):
        completed = candle(BASE_MS, high, low)
        with patch.object(bot, "api", return_value=[completed, self.forming]), \
             patch.object(bot, "now", return_value="2026-01-01T00:03:00+00:00"):
            return bot.recent_exit_trigger(self.position, current)

    def test_stop_loss_hit_closes_at_stop(self):
        reason, price, _ = self.trigger(103, 95)
        self.assertEqual(reason, "STOP_LOSS")
        self.assertEqual(price, 98.2)

    def test_fixed_take_profit_is_disabled_by_default(self):
        reason, _, observed = self.trigger(120, 99, current=120)
        self.assertIsNone(reason)
        self.assertGreaterEqual(observed["active_stop"], 98.2)

    def test_both_barriers_same_candle_stop_loss_has_priority(self):
        reason, price, _ = self.trigger(110, 94)
        self.assertEqual(reason, "STOP_LOSS")
        self.assertEqual(price, 96.0)

    def test_profit_trailing_activates_and_locks_gain(self):
        first = candle(BASE_MS, 102.0, 100.0)
        second = candle(BASE_MS + 60_000, 103.0, 100.5)
        third = candle(BASE_MS + 120_000, 101.0, 100.0)
        forming = candle(BASE_MS + 180_000, 120.0, 80.0)
        with patch.object(bot, "api", return_value=[first, second, third, forming]), \
             patch.object(bot, "now", return_value="2026-01-01T00:04:00+00:00"):
            reason, price, _ = bot.recent_exit_trigger(self.position, 100.0)
        self.assertEqual(reason, "TRAILING_STOP")
        self.assertGreater(price, 100.0)

    def test_btc_risk_off_blocks_all_new_entries(self):
        signals = [
            {"symbol": "BTCUSDT", "trend_1h": "BEARISH", "trend_15m": "BEARISH"},
            {"symbol": "ALTUSDT", "trend_1h": "BULLISH", "trend_15m": "BULLISH"},
        ]
        self.assertTrue(bot.apply_market_regime_filter(signals))
        self.assertTrue(signals[1]["market_risk_off"])
        self.assertIn("BTC risk-off", " ".join(bot.entry_quality_reasons(signals[1])))

    def test_api_failure_does_not_advance_checkpoint_or_force_exit(self):
        with patch.object(bot, "api", side_effect=RuntimeError("offline")), \
             patch.object(bot, "now", return_value="2026-01-01T00:03:00+00:00"):
            reason, _, _ = bot.recent_exit_trigger(self.position, 100.0)
        self.assertIsNone(reason)
        self.assertNotIn("last_risk_check_at", self.position)

    def test_manage_positions_persists_paper_sell_in_wallet_object(self):
        position = self.position | {
            "quantity": 2.0,
            "entry_total_idr": 3_200_000.0,
            "strategy": "EARLY_REBOUND",
            "signal_score": 80,
        }
        wallet = {"cash_idr": 1_000_000.0, "positions": [position], "trades": []}
        with patch.object(bot, "prices", return_value={"ABCUSDT": 95.0}), \
             patch.object(bot, "recent_exit_trigger",
                          return_value=("STOP_LOSS", 96.0, {"low_1m": 95.0, "high_1m": 101.0})), \
             patch.object(bot, "now", return_value="2026-01-01T00:03:00+00:00"):
            bot.manage_positions(wallet, 16_000.0)
        self.assertEqual(wallet["positions"], [])
        self.assertEqual(len(wallet["trades"]), 1)
        self.assertEqual(wallet["trades"][0]["exit_reason"], "STOP_LOSS")
        self.assertGreater(wallet["cash_idr"], 1_000_000.0)


if __name__ == "__main__":
    unittest.main()
