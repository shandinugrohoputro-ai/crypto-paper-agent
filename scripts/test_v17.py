import unittest
from scripts.v17_engine import analyze_timeframes


def klines(closes, interval_ms):
    rows=[]
    for i, close in enumerate(closes):
        p=float(close)
        rows.append([i*interval_ms, str(p*0.999), str(p*1.002), str(p*0.998), str(p), "100", (i+1)*interval_ms-1, "10000", 100, "50", "6000", "0"])
    return rows


class V17AnalysisTests(unittest.TestCase):
    def test_returns_three_timeframe_chart_payloads(self):
        rising=[100+i*0.15 for i in range(240)]
        result=analyze_timeframes(klines(rising,300000),klines(rising,900000),klines(rising,3600000))
        self.assertEqual(set(result["chart"]),{"5m","15m","1h"})
        self.assertTrue(result["chart"]["5m"])
        self.assertIn("v17_score",result["metrics"])

    def test_entry_requires_multi_timeframe_confirmation(self):
        falling=[150-i*0.1 for i in range(240)]
        result=analyze_timeframes(klines(falling,300000),klines(falling,900000),klines(falling,3600000))
        self.assertFalse(result["metrics"]["v17_entry_ready"])
        self.assertEqual(result["metrics"]["trend_1h"],"BEARISH")

    def test_chart_rows_have_ohlcv_and_ema_fields(self):
        rising=[100+i*0.1 for i in range(240)]
        result=analyze_timeframes(klines(rising,300000),klines(rising,900000),klines(rising,3600000))
        self.assertEqual(len(result["chart"]["5m"][0]),9)


if __name__=="__main__":
    unittest.main()
