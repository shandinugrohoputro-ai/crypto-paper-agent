import unittest

import sim_bot


class V23GainerLearningTests(unittest.TestCase):
    def test_24h_gainer_cohort_is_separate_from_1h_cohort(self):
        samples = []
        for index in range(8):
            samples.append({
                "symbol": "TESTUSDT",
                "horizon_minutes": 15,
                "ranking_type": "GAIN_24H",
                "label_bullish": index % 2,
                "features": {},
            })
        signal = {"symbol": "TESTUSDT"}
        daily = sim_bot.predict_pattern_probability(samples, signal, 15, "GAIN_24H")
        hourly = sim_bot.predict_pattern_probability(samples, signal, 15, "GAIN_1H")
        self.assertEqual(daily["status"], "READY")
        self.assertEqual(daily["samples"], 8)
        self.assertEqual(hourly["status"], "COLLECTING")
        self.assertEqual(hourly["samples"], 0)

    def test_1h_return_feature_is_included_in_learning_vector(self):
        features = sim_bot.learning_features({
            "return_1h_pct": 2.5,
            "change_24h_pct": 8.0,
        })
        self.assertEqual(features["return_1h_pct"], 2.5)
        vector = sim_bot._learning_vector(features)
        self.assertEqual(len(vector), len(sim_bot.LEARNING_FEATURE_KEYS))


if __name__ == "__main__":
    unittest.main()
