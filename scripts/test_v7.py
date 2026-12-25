import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_bot


class V7RiskTests(unittest.TestCase):
    def test_momentum_entry_rejects_weak_volume(self):
        signal = {
            "status": "SETUP KUAT", "momentum_score": 90,
            "rvol": 0.5, "trend_1h": "BULLISH",
        }
        self.assertFalse(sim_bot.entry_quality_ok(signal))

    def test_momentum_entry_rejects_bearish_hourly_regime(self):
        signal = {
            "status": "SETUP KUAT", "momentum_score": 90,
            "rvol": 2.0, "trend_1h": "BEARISH",
        }
        self.assertFalse(sim_bot.entry_quality_ok(signal))

    def test_rebound_entry_requires_confirmation_and_rising_rsi(self):
        signal = {
            "status": "SETUP REBOUND", "rebound_score": 90,
            "rebound_confirmed": True, "rsi_rising": False,
            "rvol": 2.0,
        }
        self.assertFalse(sim_bot.entry_quality_ok(signal))
        signal["rsi_rising"] = True
        self.assertTrue(sim_bot.entry_quality_ok(signal))

    def test_stop_loss_cooldown(self):
        closed = (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()
        wallet = {"trades": [{
            "symbol": "ABCUSDT", "exit_reason": "STOP_LOSS", "closed_at": closed
        }]}
        self.assertTrue(sim_bot.recent_stop_cooldown(wallet, "ABCUSDT"))
        self.assertFalse(sim_bot.recent_stop_cooldown(wallet, "XYZUSDT"))

    def test_trailing_stop_activates_after_three_percent_peak(self):
        now = datetime.now(timezone.utc)
        candle_time = int((now - timedelta(minutes=1)).timestamp() * 1000)
        row = [candle_time, "103", "105", "102", "104", "1000", 0, "1000", 1, "500", "500", 0]
        forming = [candle_time + 60000, "104", "104", "104", "104", "1", 0, "1", 1, "1", "1", 0]
        position = {
            "symbol": "ABCUSDT", "entry_price_usdt": 100,
            "stop_loss_usdt": 96, "take_profit_usdt": 108,
            "peak_price_usdt": 100, "opened_at": (now - timedelta(minutes=10)).isoformat(),
            "last_risk_check_at": (now - timedelta(minutes=3)).isoformat(),
        }
        with patch.object(sim_bot, "api", return_value=[row, forming]):
            reason, _, observed = sim_bot.recent_exit_trigger(position, 104)
        self.assertIsNone(reason)
        self.assertTrue(position["trailing_active"])
        self.assertGreater(observed["active_stop"], 100)
        self.assertAlmostEqual(position["peak_price_usdt"], 105)


if __name__ == "__main__":
    unittest.main()
