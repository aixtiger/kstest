"""Trend detection and analyst sell-signal logic.

Everything here is pure (no network), so it is easy to test and tweak.

Definitions (all thresholds live in Settings and can be changed in the UI):

* Trend
    - "up"       : close > long SMA and short SMA > long SMA
    - "down"     : close < long SMA and short SMA < long SMA
    - "sideways" : anything else
* Downtrend started: the short SMA crossed below the long SMA within the
  last `crossover_lookback_days` trading days and the trend is still "down".
* Analysts recommend selling, if any of these hold:
    - consensus rating (1 = strong buy ... 5 = strong sell) >= `sell_rating_threshold`
    - share of sell + strong-sell ratings >= `sell_share_threshold`
    - a firm downgraded the stock to a sell-type grade in the last
      `downgrade_lookback_days` days
* Alert = downtrend started AND analysts recommend selling.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field
from datetime import date, datetime, timedelta
from typing import Iterable, Optional, Sequence

SELL_GRADES = {
    "sell", "strong sell", "underperform", "underweight", "reduce",
    "market underperform", "sector underperform", "negative",
}


@dataclass
class Settings:
    short_window: int = 20
    long_window: int = 50
    crossover_lookback_days: int = 10
    sell_rating_threshold: float = 3.5
    sell_share_threshold: float = 0.30
    downgrade_lookback_days: int = 30
    check_interval_minutes: int = 60

    @classmethod
    def from_dict(cls, d: dict) -> "Settings":
        s = cls()
        for k, v in (d or {}).items():
            if hasattr(s, k) and v is not None and v != "":
                cur = getattr(s, k)
                setattr(s, k, type(cur)(v))
        if s.short_window >= s.long_window:
            raise ValueError("short_window must be smaller than long_window")
        return s

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AnalystData:
    """Normalised analyst information from any provider."""
    name: Optional[str] = None                   # company name, if the provider knows it
    rating_mean: Optional[float] = None          # 1 strong buy .. 5 strong sell
    rating_key: Optional[str] = None             # e.g. "buy", "hold", "underperform"
    strong_buy: int = 0
    buy: int = 0
    hold: int = 0
    sell: int = 0
    strong_sell: int = 0
    # list of {"date": "YYYY-MM-DD", "firm": str, "to_grade": str, "from_grade": str, "action": str}
    recent_changes: list = field(default_factory=list)

    @property
    def total(self) -> int:
        return self.strong_buy + self.buy + self.hold + self.sell + self.strong_sell


def sma(values: Sequence[float], window: int) -> list[Optional[float]]:
    out: list[Optional[float]] = []
    running = 0.0
    for i, v in enumerate(values):
        running += v
        if i >= window:
            running -= values[i - window]
        out.append(running / window if i >= window - 1 else None)
    return out


def analyse_prices(dates: Sequence[str], closes: Sequence[float], s: Settings) -> dict:
    """Return trend info plus series for charting."""
    short = sma(closes, s.short_window)
    long_ = sma(closes, s.long_window)
    result = {
        "trend": "unknown",
        "downtrend_started": False,
        "crossover_date": None,
        "last_close": closes[-1] if closes else None,
        "change_pct_20d": None,
        "sma_short": short[-1] if short else None,
        "sma_long": long_[-1] if long_ else None,
        "series": {"dates": list(dates), "close": list(closes), "sma_short": short, "sma_long": long_},
    }
    if len(closes) < s.long_window + 1 or long_[-1] is None:
        return result

    c, ss, ll = closes[-1], short[-1], long_[-1]
    if c > ll and ss > ll:
        trend = "up"
    elif c < ll and ss < ll:
        trend = "down"
    else:
        trend = "sideways"
    result["trend"] = trend

    if len(closes) > 20 and closes[-21]:
        result["change_pct_20d"] = round((c / closes[-21] - 1) * 100, 2)

    # most recent bearish crossover (short goes from >= long to < long)
    n = len(closes)
    start = max(1, n - s.crossover_lookback_days)
    for i in range(n - 1, start - 1, -1):
        a0, b0, a1, b1 = short[i - 1], long_[i - 1], short[i], long_[i]
        if None in (a0, b0, a1, b1):
            break
        if a0 >= b0 and a1 < b1:
            result["crossover_date"] = dates[i]
            result["downtrend_started"] = trend == "down"
            break
    return result


def _parse_date(x) -> Optional[date]:
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    try:
        return datetime.fromisoformat(str(x)[:10]).date()
    except ValueError:
        return None


def analyse_analysts(a: Optional[AnalystData], s: Settings, today: Optional[date] = None) -> dict:
    today = today or date.today()
    out = {"recommend_sell": False, "reasons": [], "rating_mean": None, "rating_key": None,
           "counts": None, "sell_share": None, "recent_sell_downgrades": []}
    if a is None:
        out["reasons"].append("No analyst data available")
        return out

    out["rating_mean"] = a.rating_mean
    out["rating_key"] = a.rating_key
    if a.total:
        out["counts"] = {"strong_buy": a.strong_buy, "buy": a.buy, "hold": a.hold,
                         "sell": a.sell, "strong_sell": a.strong_sell}
        out["sell_share"] = round((a.sell + a.strong_sell) / a.total, 3)

    reasons = []
    if a.rating_mean is not None and a.rating_mean >= s.sell_rating_threshold:
        reasons.append(f"Consensus rating {a.rating_mean:.2f} (>= {s.sell_rating_threshold}, 5 = strong sell)")
    if a.rating_key and a.rating_key.replace("_", " ").lower() in SELL_GRADES:
        reasons.append(f"Consensus is '{a.rating_key}'")
    if out["sell_share"] is not None and out["sell_share"] >= s.sell_share_threshold:
        reasons.append(f"{out['sell_share']:.0%} of analysts rate it sell/strong sell")

    cutoff = today - timedelta(days=s.downgrade_lookback_days)
    for ch in a.recent_changes or []:
        d = _parse_date(ch.get("date"))
        grade = (ch.get("to_grade") or "").strip().lower()
        if d and d >= cutoff and grade in SELL_GRADES:
            out["recent_sell_downgrades"].append(ch)
    if out["recent_sell_downgrades"]:
        firms = ", ".join(sorted({c.get("firm", "?") for c in out["recent_sell_downgrades"]}))
        reasons.append(f"Recently rated sell by: {firms}")

    out["reasons"] = reasons
    out["recommend_sell"] = bool(reasons)
    return out


def evaluate(trend: dict, analysts: dict) -> dict:
    """Combine trend + analyst views into a status for the dashboard."""
    down = trend.get("downtrend_started")
    sell = analysts.get("recommend_sell")
    if down and sell:
        status = "alert"
    elif down or (sell and trend.get("trend") == "down"):
        status = "watch"
    else:
        status = "ok"
    return {"status": status, "alert": status == "alert"}
