import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from analysis import AnalystData, Settings, analyse_analysts, analyse_prices, evaluate, sma  # noqa: E402

S = Settings(short_window=3, long_window=6, crossover_lookback_days=3)


def dates(n):
    return [f"d{i}" for i in range(n)]


def test_sma():
    assert sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]


def test_uptrend():
    closes = [float(i) for i in range(1, 20)]
    r = analyse_prices(dates(19), closes, S)
    assert r["trend"] == "up" and not r["downtrend_started"]


def test_fresh_downtrend_detected():
    closes = [float(i) for i in range(1, 15)] + [12, 9, 6]
    r = analyse_prices(dates(len(closes)), closes, S)
    assert r["trend"] == "down"
    assert r["downtrend_started"] and r["crossover_date"] is not None


def test_old_downtrend_not_new():
    closes = [float(i) for i in range(1, 15)] + [float(x) for x in range(13, 0, -1)]
    r = analyse_prices(dates(len(closes)), closes, S)
    assert r["trend"] == "down" and not r["downtrend_started"]


def test_too_little_data():
    assert analyse_prices(dates(3), [1, 2, 3], S)["trend"] == "unknown"


def test_analyst_buy_is_not_sell():
    a = AnalystData(rating_mean=1.8, rating_key="buy", strong_buy=5, buy=10, hold=3)
    assert not analyse_analysts(a, Settings())["recommend_sell"]


def test_analyst_sell_by_rating_share_and_downgrade():
    s = Settings()
    assert analyse_analysts(AnalystData(rating_mean=3.8), s)["recommend_sell"]
    assert analyse_analysts(AnalystData(buy=2, hold=3, sell=3), s)["recommend_sell"]
    today = date(2026, 12, 1)
    recent = AnalystData(rating_mean=2.2, recent_changes=[{"date": (today - timedelta(days=3)).isoformat(),
                                                           "firm": "X", "to_grade": "Underperform"}])
    old = AnalystData(rating_mean=2.2, recent_changes=[{"date": (today - timedelta(days=90)).isoformat(),
                                                        "firm": "X", "to_grade": "Sell"}])
    assert analyse_analysts(recent, s, today)["recommend_sell"]
    assert not analyse_analysts(old, s, today)["recommend_sell"]


def test_evaluate():
    assert evaluate({"downtrend_started": True, "trend": "down"}, {"recommend_sell": True})["alert"]
    assert evaluate({"downtrend_started": True, "trend": "down"}, {"recommend_sell": False})["status"] == "watch"
    assert evaluate({"downtrend_started": False, "trend": "up"}, {"recommend_sell": False})["status"] == "ok"


def test_settings_validation():
    import pytest
    with pytest.raises(ValueError):
        Settings.from_dict({"short_window": 60, "long_window": 50})
