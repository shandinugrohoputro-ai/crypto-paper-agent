import unittest
from unittest.mock import patch
from sim_bot import v41_entry_block_reasons

class V41StrategyRepairTests(unittest.TestCase):
    def test_entry_pause_blocks_all_new_entries(self):
        with patch("sim_bot.V41_ENTRY_ENABLED", False):
            self.assertTrue(v41_entry_block_reasons({"symbol":"TESTUSDT"}))

    def test_low_probability_is_not_accepted_when_gate_is_enabled(self):
        with patch("sim_bot.V41_ENTRY_ENABLED", True), \\
             patch("sim_bot.V41_MIN_ENTRY_PROBABILITY", 0.55), \\
             patch("sim_bot.V41_MIN_ENTRY_SCORE", 72):
            signal = {"symbol":"TESTUSDT", "score":99,
                "ai_premover_probability_15m":0.31, "trend_15m":"BULLISH", "trend_1h":"BULLISH"}
            reasons = v41_entry_block_reasons(signal)
            self.assertTrue(any("di bawah ambang V41" in reason for reason in reasons))

if __name__ == "__main__":
    unittest.main()
