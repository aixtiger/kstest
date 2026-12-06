"""Market data providers.

Default: Yahoo Finance via the `yfinance` package (free, no API key).
Set STOCK_DATA=demo to use generated data (handy offline or for testing).
"""
from __future__ import annotations

import math
import os
import random
import threading
import time
from datetime import date, timedelta

from analysis import AnalystData

CACHE_SECONDS = int(os.environ.get("CACHE_SECONDS", "900"))
_cache: dict = {}
_lock = threading.Lock()


def _cached(key, fn):
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    val = fn()
    with _lock:
        _cache[key] = (now, val)
    return val


def clear_cache():
    with _lock:
        _cache.clear()


class YahooProvider:
    name = "Yahoo Finance"

    def prices(self, ticker: str, days: int = 365):
        # 2 years covers even a 200-day long average; `days` is unused for Yahoo
        def load():
            import yfinance as yf
            hist = yf.Ticker(ticker).history(period="2y", interval="1d", auto_adjust=True)
            if hist is None or hist.empty:
                raise ValueError(f"No price data for {ticker}")
            hist = hist.dropna(subset=["Close"])
            return ([d.strftime("%Y-%m-%d") for d in hist.index], [round(float(x), 4) for x in hist["Close"]])
        return _cached(("p", ticker, days), load)

    def analysts(self, ticker: str) -> AnalystData:
        def load():
            import yfinance as yf
            t = yf.Ticker(ticker)
            a = AnalystData()
            try:
                info = t.info or {}
                a.rating_mean = info.get("recommendationMean")
                a.rating_key = info.get("recommendationKey")
                a.name = info.get("shortName")
            except Exception:
                pass
            try:
                rs = t.recommendations_summary
                if rs is not None and not rs.empty:
                    row = rs[rs["period"] == "0m"].iloc[0] if "period" in rs else rs.iloc[0]
                    a.strong_buy, a.buy, a.hold = int(row["strongBuy"]), int(row["buy"]), int(row["hold"])
                    a.sell, a.strong_sell = int(row["sell"]), int(row["strongSell"])
            except Exception:
                pass
            try:
                ud = t.upgrades_downgrades
                if ud is not None and not ud.empty:
                    cutoff = date.today() - timedelta(days=120)
                    for idx, r in ud.iterrows():
                        d = idx.date() if hasattr(idx, "date") else idx
                        if d < cutoff:
                            continue
                        a.recent_changes.append({
                            "date": d.isoformat(), "firm": str(r.get("Firm", "")),
                            "to_grade": str(r.get("ToGrade", "")), "from_grade": str(r.get("FromGrade", "")),
                            "action": str(r.get("Action", "")),
                        })
            except Exception:
                pass
            return a
        return _cached(("a", ticker), load)


class DemoProvider:
    """Deterministic fake data. Tickers starting with 'D' trend down and get sell ratings."""
    name = "Demo data"

    def prices(self, ticker: str, days: int = 365):
        rnd = random.Random(ticker)
        start = date.today() - timedelta(days=days)
        bearish = ticker.upper().startswith("D")
        price = 50 + rnd.random() * 150
        dates, closes = [], []
        n = int(days * 5 / 7)
        for i in range(n):
            d = start + timedelta(days=int(i * 7 / 5))
            drift = 0.0012
            if bearish and i > n - 25:
                drift = -0.012
            price *= 1 + drift + rnd.gauss(0, 0.012) + 0.004 * math.sin(i / 15)
            dates.append(d.isoformat())
            closes.append(round(price, 2))
        return dates, closes

    def analysts(self, ticker: str) -> AnalystData:
        if ticker.upper().startswith("D"):
            return AnalystData(rating_mean=3.7, rating_key="underperform", buy=2, hold=5, sell=4, strong_sell=2,
                               recent_changes=[{"date": (date.today() - timedelta(days=5)).isoformat(),
                                                "firm": "Demo Securities", "to_grade": "Sell",
                                                "from_grade": "Hold", "action": "down"}])
        return AnalystData(rating_mean=1.9, rating_key="buy", strong_buy=8, buy=12, hold=6, sell=1)


def get_provider():
    return DemoProvider() if os.environ.get("STOCK_DATA", "").lower() == "demo" else YahooProvider()
