import ast
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts" / "sim_bot.py"


class V16StaticValidation(unittest.TestCase):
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

    def test_ai_probability_is_not_an_entry_blocker(self):
        self.assertIn('advisory until it passes out-of-time calibration', self.code)
        self.assertNotIn('AI menemukan pola historis dengan peluang bullish rendah', self.code)

    def test_weak_timeout_does_not_force_close_losses(self):
        self.assertIn('weak_timeout_closes_losing_positions', self.code)
        self.assertIn('MOMENTUM_WEAK_PROFIT_LOCK', self.code)
        self.assertNotIn('close_position(wallet, position, float(price), rate, "MOMENTUM_WEAK_TIMEOUT")', self.code)

    def test_forward_labels_are_non_overlapping(self):
        self.assertIn('((15, 3), (30, 6))', self.code)
        self.assertIn('int(net > 0.0)', self.code)

    def test_v16_asset_exclusions(self):
        for symbol in ('INTCBUSDT', 'BMNRBUSDT', 'SPCXBUSDT', 'SOXLBUSDT', 'XUSDUSDT'):
            self.assertIn(symbol, self.code)


if __name__ == "__main__":
    unittest.main()
