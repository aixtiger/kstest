# Stock Trends & Sell Alerts

A small web app that shows whether each of your stocks is trending **up**, **down** or **sideways**, and
alerts you when a stock **starts a downtrend _and_ analysts recommend selling it**.

![dashboard](docs/screenshot.png)

## Run it

```bash
cd stock_trends
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000, type your tickers (e.g. `AAPL, MSFT, TSLA`; optional shares and buy price
for profit/loss), and you're set. Holdings, rules and alerts are saved in `stocks.db` next to the app.

Want to try it without live data? Run with `STOCK_DATA=demo` (Windows PowerShell: `$env:STOCK_DATA="demo"`).
Demo tickers starting with "D" behave like falling, sell-rated stocks.

## How the signals work

All thresholds can be changed on the page under **Alert rules**.

| Signal | Default rule |
|---|---|
| Trend **up** | price above the 50-day average and 20-day average above the 50-day |
| Trend **down** | price below the 50-day average and 20-day average below the 50-day |
| **Downtrend started** | the 20-day average crossed below the 50-day within the last 10 trading days |
| **Analysts recommend selling** | any of: consensus rating ≥ 3.5 (1 strong buy … 5 strong sell), ≥ 30% of analysts at sell/strong sell, or a firm downgraded it to Sell/Underperform/Underweight in the last 30 days |
| **ALERT** | downtrend started **and** analysts recommend selling |
| **WATCH** | trending down with only one of the two signals |

Each crossover alerts once, so you are not spammed every hour.

## Data

Prices and analyst ratings come from Yahoo Finance via [`yfinance`](https://github.com/ranaroussi/yfinance):
free and no API key, but unofficial, so Yahoo can rate-limit or change it. Data is cached for 15 minutes
(`CACHE_SECONDS`). Providers live in `data.py`; adding another (e.g. Finnhub or Financial Modeling Prep)
means writing one class with `prices()` and `analysts()`.

## Alerts

* **In the app**: the Alerts panel, plus desktop notifications once you click *Enable browser notifications*
  (the page must be open).
* **E-mail (optional)**: set these environment variables before starting the app:

  | Variable | Example |
  |---|---|
  | `ALERT_EMAIL_TO` | you@example.com |
  | `SMTP_HOST` / `SMTP_PORT` | smtp.gmail.com / 587 |
  | `SMTP_USER` / `SMTP_PASSWORD` | your address / a Gmail App Password |

The app checks every 60 minutes while it runs (changeable), and *Check now* runs a check on demand.

## Other settings

`PORT` (default 5000), `HOST` (default 127.0.0.1), `STOCK_DB` (database path), `DISABLE_SCHEDULER=1`.

## Tests

```bash
pip install pytest && python -m pytest tests
```

_Not financial advice: the signals are simple rules meant to prompt a closer look._
