"""Check YahooProvider's parsing of yfinance's data shapes, without network."""
import os
import sys
import types
from datetime import date, timedelta

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import data  # noqa: E402


class FakeTicker:
    def __init__(self, sym):
        idx = pd.date_range(end=pd.Timestamp.today(), periods=60, freq="B", tz="America/New_York")
        self._hist = pd.DataFrame({"Close": [100.0 + i for i in range(60)]}, index=idx)
        self.info = {"recommendationMean": 3.6, "recommendationKey": "underperform", "shortName": "Fake Co"}
        self.recommendations_summary = pd.DataFrame(
            [{"period": "0m", "strongBuy": 1, "buy": 2, "hold": 3, "sell": 4, "strongSell": 5},
             {"period": "-1m", "strongBuy": 9, "buy": 9, "hold": 9, "sell": 0, "strongSell": 0}])
        recent = pd.Timestamp(date.today() - timedelta(days=3))
        old = pd.Timestamp(date.today() - timedelta(days=400))
        self.upgrades_downgrades = pd.DataFrame(
            {"Firm": ["A", "B"], "ToGrade": ["Sell", "Buy"], "FromGrade": ["Hold", "Hold"], "Action": ["down", "up"]},
            index=pd.Index([recent, old], name="GradeDate"))

    def history(self, **kw):
        return self._hist


def test_yahoo_parsing(monkeypatch):
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=FakeTicker))
    data.clear_cache()
    p = data.YahooProvider()
    dates, closes = p.prices("FAKE")
    assert len(dates) == 60 and closes[0] == 100.0
    a = p.analysts("FAKE")
    assert a.name == "Fake Co" and a.rating_mean == 3.6
    assert (a.strong_buy, a.sell, a.strong_sell) == (1, 4, 5)
    assert len(a.recent_changes) == 1 and a.recent_changes[0]["to_grade"] == "Sell"
