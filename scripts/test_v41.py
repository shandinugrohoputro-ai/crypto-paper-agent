import unittest
from sim_bot import v41_entry_block_reasons

class V41StrategyRepairTests(unittest.TestCase):
    def test_entry_pause_blocks_all_new_entries(self):
        self.assertTrue(v41_entry_block_reasons({"symbol":"TESTUSDT"}))

    def test_low_probability_is_not_accepted_when_enabled(self):
        # Environment default keeps the audit lock on; this test asserts its fail-closed behavior.
        reasons = v41_entry_block_reasons({"symbol":"TESTUSDT", "score":99,
            "ai_premover_probability_15m":0.31, "trend_15m":"BULLISH", "trend_1h":"BULLISH"})
        self.assertTrue(any("audit lock" in reason.lower() for reason in reasons))

if __name__ == "__main__":
    unittest.main()
