"""Stock trend & sell-alert web app.

Run:  python app.py      then open http://localhost:5000
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from flask import Flask, jsonify, render_template, request

import analysis
import data
import notify
import store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("stock_trends")

app = Flask(__name__)
provider = data.get_provider()
TICKER_RE = re.compile(r"^[A-Z0-9.\-^=]{1,15}$")


def settings() -> analysis.Settings:
    return analysis.Settings.from_dict(store.get_settings())


def analyse_ticker(ticker: str, s: analysis.Settings, include_series=False) -> dict:
    out = {"ticker": ticker}
    try:
        dates, closes = provider.prices(ticker)
        trend = analysis.analyse_prices(dates, closes, s)
    except Exception as e:
        log.warning("price fetch failed for %s: %s", ticker, e)
        return {**out, "error": f"Could not load prices: {e}"}
    try:
        a = provider.analysts(ticker)
    except Exception as e:
        log.warning("analyst fetch failed for %s: %s", ticker, e)
        a = None
    an = analysis.analyse_analysts(a, s)
    ev = analysis.evaluate(trend, an)
    series = trend.pop("series")
    if include_series:
        out["series"] = series
    out.update(name=getattr(a, "name", None), trend=trend, analysts=an, **ev)
    return out


def analyse_many(tickers, s):
    if not tickers:
        return []
    with ThreadPoolExecutor(max_workers=6) as ex:
        return list(ex.map(lambda t: analyse_ticker(t, s), tickers))


def run_check() -> list:
    """Analyse every holding and record new alerts. Returns newly created alerts."""
    s = settings()
    new = []
    for r in analyse_many([h["ticker"] for h in store.list_holdings()], s):
        if not r.get("alert"):
            continue
        t = r["ticker"]
        key = f"{t}:{r['trend']['crossover_date']}"
        msg = (f"{t} has started a downtrend (short average crossed below long average on "
               f"{r['trend']['crossover_date']}) and analysts lean to sell: "
               + "; ".join(r["analysts"]["reasons"]))
        if store.add_alert(t, key, msg, {"trend": r["trend"], "analysts": r["analysts"]}):
            log.info("ALERT %s", msg)
            new.append({"ticker": t, "message": msg})
    if new:
        body = "\n\n".join(a["message"] for a in new)
        notify.send_email(f"Sell alert: {', '.join(a['ticker'] for a in new)}", body)
    return new


def scheduler_loop():
    while True:
        try:
            data.clear_cache()
            run_check()
        except Exception:
            log.exception("scheduled check failed")
        time.sleep(max(5, settings().check_interval_minutes) * 60)


# --- routes -----------------------------------------------------------------
@app.get("/")
def index():
    return render_template("index.html", provider=provider.name, email=notify.email_enabled())


@app.get("/api/holdings")
def get_holdings():
    return jsonify(store.list_holdings())


@app.post("/api/holdings")
def add_holdings():
    body = request.get_json(force=True) or {}
    raw = body.get("tickers") or body.get("ticker") or ""
    tickers = [t.strip().upper() for t in re.split(r"[\s,;]+", raw) if t.strip()]
    bad = [t for t in tickers if not TICKER_RE.match(t)]
    if not tickers or bad:
        return jsonify(error=f"Invalid ticker(s): {', '.join(bad) or '(none)'}"), 400

    def num(x):
        return float(x) if x not in (None, "") else None
    for t in tickers:
        store.upsert_holding(t, num(body.get("shares")), num(body.get("buy_price")))
    return jsonify(store.list_holdings())


@app.delete("/api/holdings/<ticker>")
def remove_holding(ticker):
    store.delete_holding(ticker.upper())
    return jsonify(store.list_holdings())


@app.get("/api/overview")
def overview():
    s = settings()
    holdings = store.list_holdings()
    results = analyse_many([h["ticker"] for h in holdings], s)
    for h, r in zip(holdings, results):
        r["holding"] = h
    return jsonify(results)


@app.get("/api/stock/<ticker>")
def stock(ticker):
    return jsonify(analyse_ticker(ticker.upper(), settings(), include_series=True))


@app.get("/api/settings")
def get_settings():
    return jsonify(settings().to_dict())


@app.post("/api/settings")
def post_settings():
    try:
        s = analysis.Settings.from_dict({**store.get_settings(), **(request.get_json(force=True) or {})})
    except (ValueError, TypeError) as e:
        return jsonify(error=str(e)), 400
    store.save_settings(s.to_dict())
    return jsonify(s.to_dict())


@app.get("/api/alerts")
def alerts():
    return jsonify(store.list_alerts())


@app.post("/api/alerts/read")
def alerts_read():
    store.mark_alerts_read()
    return jsonify(ok=True)


@app.post("/api/check")
def check_now():
    data.clear_cache()
    return jsonify(new_alerts=run_check())


store.init()

if __name__ == "__main__":
    if os.environ.get("DISABLE_SCHEDULER") != "1":
        threading.Thread(target=scheduler_loop, daemon=True).start()
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")))
