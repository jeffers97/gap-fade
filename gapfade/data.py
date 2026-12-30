"""Daily prices: five years of S&P 500 members from a public dataset, cleaned."""

import urllib.request
from pathlib import Path

import pandas as pd

URL = "https://raw.githubusercontent.com/plotly/datasets/master/all_stocks_5yr.csv"
CACHE = Path("data/prices.csv")
# A one-night move this large is almost always a split or spin-off, not a tradable gap.
LARGEST_REAL_GAP = 0.30


def download(path=CACHE):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, path)
    return path


def clean(raw):
    """Adds yesterday's close and the opening gap, and drops rows that cannot be real."""
    bars = raw.rename(columns={"Name": "symbol"}).dropna().sort_values(["symbol", "date"])
    bars["previous_close"] = bars.groupby("symbol")["close"].shift()
    bars["gap"] = bars["open"] / bars["previous_close"] - 1
    prices = bars[["open", "high", "low", "close"]]
    possible = (bars["high"] >= prices.max(axis=1) - 1e-6) & (bars["low"] <= prices.min(axis=1) + 1e-6)
    return bars[possible & (bars["gap"].abs() < LARGEST_REAL_GAP)].reset_index(drop=True)


def load():
    return clean(pd.read_csv(download(), parse_dates=["date"]))
