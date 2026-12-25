import ast
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts" / "sim_bot.py"


class V17StaticValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code = SOURCE.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.code)

    def test_python_syntax(self):
        compile(self.tree, str(SOURCE), "exec")

    def test_fee_and_slippage_are_separate(self):
        self.assertIn('FEE_PER_SIDE_PCT', self.code)
        self.assertIn('SLIPPAGE_PER_SIDE_PCT', self.code)
        self.assertIn('COST = FEE_PER_SIDE + SLIPPAGE_PER_SIDE', self.code)

    def test_entry_requires_multi_timeframe_confirmation(self):
        self.assertIn('v17_entry_ready', self.code)
        self.assertIn('trigger_5m_confirmed', self.code)
        self.assertIn('trend_15m', self.code)

    def test_fixed_15m_loss_timer_removed(self):
        self.assertIn('time_based_loss_exit_enabled": False', self.code)
        self.assertNotIn('CONTINUOUS_NEGATIVE_15M', self.code)
        self.assertNotIn('MOMENTUM_WEAK_PROFIT_LOCK', self.code)

    def test_structure_exit_requires_confirmation(self):
        self.assertIn('structure_break_count', self.code)
        self.assertIn('MTF_STRUCTURE_INVALIDATION', self.code)

    def test_forward_labels_include_60m(self):
        self.assertIn('((15, 3), (30, 6), (60, 12))', self.code)
        self.assertIn('prediction_60m', self.code)

    def test_v17_asset_exclusions(self):
        for symbol in ('INTCBUSDT', 'BMNRBUSDT', 'SPCXBUSDT', 'SOXLBUSDT', 'XUSDUSDT'):
            self.assertIn(symbol, self.code)


if __name__ == "__main__":
    unittest.main()
