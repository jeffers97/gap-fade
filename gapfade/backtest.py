"""Turns prices into trades, and trades into daily returns."""

import numpy as np
import pandas as pd

DAYS_PER_YEAR = 252
LARGEST_POSITION = 0.10  # no stock gets more than a tenth of the account


def trades(bars, rule, stop_first=True):
    """One row per trade, before costs: enter at the open, leave at the target, stop or close.

    A daily bar shows that both the target and the stop were touched, but not which came first.
    `stop_first=True` assumes the worse order. Setting it to False is the mistake that makes
    this strategy look spectacular.
    """
    day = bars[bars["gap"].abs().between(rule.min_gap, rule.max_gap)]
    entry = day["open"].to_numpy()
    distance = entry - day["previous_close"].to_numpy()
    side = -np.sign(distance)
    target = entry - distance * rule.target
    stop = entry + distance * rule.stop
    high, low = day["high"].to_numpy(), day["low"].to_numpy()
    hit_target = np.where(side > 0, high >= target, low <= target)
    hit_stop = np.where(side > 0, low <= stop, high >= stop)

    close = day["close"].to_numpy()
    if stop_first:
        leave = np.where(hit_stop, stop, np.where(hit_target, target, close))
    else:
        leave = np.where(hit_target, target, np.where(hit_stop, stop, close))
    return pd.DataFrame(
        {
            "date": day["date"].to_numpy(),
            "symbol": day["symbol"].to_numpy(),
            "side": side.astype(int),
            "gap": day["gap"].abs().to_numpy(),
            "gross": side * (leave / entry - 1),
            "unclear": hit_target & hit_stop,
        }
    )


def daily(results, dates):
    """Splits the account evenly across the day's trades, never more than a tenth in one.

    Returns the day's return before costs and the share of the account that was traded.
    """
    grouped = results.groupby("date")["gross"].agg(["mean", "size"]).reindex(dates)
    invested = (grouped["size"].fillna(0) * LARGEST_POSITION).clip(upper=1)
    return pd.DataFrame({"gross": grouped["mean"].fillna(0) * invested, "invested": invested})


def after_costs(days, cost):
    """`cost` is paid on the way in and again on the way out, as a fraction of the position."""
    return days["gross"] - 2 * cost * days["invested"]


def summary(returns):
    growth = (1 + returns).cumprod()
    spread = returns.std()
    return {
        "annual_return": growth.iloc[-1] ** (DAYS_PER_YEAR / len(returns)) - 1,
        "sharpe": returns.mean() / spread * DAYS_PER_YEAR**0.5 if spread else 0.0,
        "worst_drop": (growth / growth.cummax().clip(lower=1) - 1).min(),
    }
