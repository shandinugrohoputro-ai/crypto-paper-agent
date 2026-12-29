import unittest
from sim_bot import v40_is_tracking_candidate

class V40RadarLearningTests(unittest.TestCase):
    def test_tracks_premover_flow_candidate(self):
        self.assertTrue(v40_is_tracking_candidate({'v24_pre_mover_candidate': True}))
    def test_tracks_accumulation_candidate(self):
        self.assertTrue(v40_is_tracking_candidate({'v26_accumulation_quality_score': 35}))
    def test_tracks_orderbook_candidate(self):
        self.assertTrue(v40_is_tracking_candidate({'v38_orderbook_checked': True}))
    def test_tracks_top3_1h(self):
        self.assertTrue(v40_is_tracking_candidate({'mover_1h_rank': 3}))
    def test_tracks_top5_24h(self):
        self.assertTrue(v40_is_tracking_candidate({'mover_24h_rank': 5}))
    def test_ignores_unrelated_low_signal(self):
        self.assertFalse(v40_is_tracking_candidate({'v26_accumulation_quality_score': 12, 'rvol': 0.5}))

if __name__ == '__main__':
    unittest.main()
