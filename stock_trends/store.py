"""SQLite storage for holdings, settings and alerts."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone

DB_PATH = os.environ.get("STOCK_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "stocks.db"))
_lock = threading.Lock()


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _lock, _conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS holdings (
            ticker TEXT PRIMARY KEY,
            shares REAL,
            buy_price REAL,
            added_at TEXT
        );
        CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT,
            created_at TEXT,
            signal_key TEXT UNIQUE,
            message TEXT,
            details TEXT,
            read INTEGER DEFAULT 0
        );
        """)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- holdings ---------------------------------------------------------------
def list_holdings():
    with _conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM holdings ORDER BY ticker")]


def upsert_holding(ticker, shares=None, buy_price=None):
    with _lock, _conn() as c:
        c.execute("""INSERT INTO holdings (ticker, shares, buy_price, added_at) VALUES (?,?,?,?)
                     ON CONFLICT(ticker) DO UPDATE SET shares=excluded.shares, buy_price=excluded.buy_price""",
                  (ticker, shares, buy_price, now_iso()))


def delete_holding(ticker):
    with _lock, _conn() as c:
        c.execute("DELETE FROM holdings WHERE ticker=?", (ticker,))


# --- settings ---------------------------------------------------------------
def get_settings() -> dict:
    with _conn() as c:
        return {r["k"]: json.loads(r["v"]) for r in c.execute("SELECT k, v FROM settings")}


def save_settings(d: dict):
    with _lock, _conn() as c:
        for k, v in d.items():
            c.execute("INSERT INTO settings (k, v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                      (k, json.dumps(v)))


# --- alerts -----------------------------------------------------------------
def add_alert(ticker, signal_key, message, details) -> bool:
    """Insert an alert; returns False if this exact signal was already alerted."""
    with _lock, _conn() as c:
        try:
            c.execute("INSERT INTO alerts (ticker, created_at, signal_key, message, details) VALUES (?,?,?,?,?)",
                      (ticker, now_iso(), signal_key, message, json.dumps(details)))
            return True
        except sqlite3.IntegrityError:
            return False


def list_alerts(limit=100):
    with _conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,))]
    for r in rows:
        r["details"] = json.loads(r["details"] or "{}")
        r["read"] = bool(r["read"])
    return rows


def mark_alerts_read():
    with _lock, _conn() as c:
        c.execute("UPDATE alerts SET read=1 WHERE read=0")
