"""Runs the whole study and writes the numbers the report page draws."""

import json
from pathlib import Path

import numpy as np

from .backtest import daily, trades
from .data import load
from .rules import Rule
from .walkforward import cost_table, run_all

OLD_RULE = Rule(0.005, 0.03, target=1.5, stop=1.0)  # the settings the first version of the bot used
OLD_RISK = 0.02  # it risked 2% of the account on every trade, with no limit on position size
BEST_LOOKING = Rule()
COSTS = (0, 0.00025, 0.0005, 0.001, 0.0015)


def one_stock(bars, symbol):
    """The old bot's account on one stock, under each guess about which exit came first."""
    curves = {}
    for name, stop_first in (("stop_first", True), ("target_first", False)):
        t = trades(bars[bars["symbol"] == symbol], OLD_RULE, stop_first)
        curves[name] = (1 + t["gross"] * OLD_RISK / t["gap"]).cumprod()
    return {
        "symbol": symbol,
        "trades": len(t),
        "unclear": int(t["unclear"].sum()),
        "dates": t["date"].dt.strftime("%Y-%m-%d").tolist(),
        **{name: [float(f"{v:.4g}") for v in curve] for name, curve in curves.items()},
    }


def by_year(results):
    """Average trade per year in basis points before costs, split by direction."""
    years = results["date"].dt.year
    table = results.groupby([years, "side"])["gross"].mean().unstack() * 1e4
    count = results.groupby(years).size()
    return [
        {"year": int(y), "buys": round(row[1], 1), "shorts": round(row[-1], 1), "trades": int(count[y])}
        for y, row in table.iterrows()
        if count.index[0] <= y < count.index[-1]  # the last year holds only a few weeks
    ]


def run():
    bars = load()
    dates = np.sort(bars["date"].unique())
    best = trades(bars, BEST_LOOKING)
    days = daily(best, dates)
    return {
        "from": str(dates[0])[:10],
        "to": str(dates[-1])[:10],
        "stocks": int(bars["symbol"].nunique()),
        "old": one_stock(bars, "AMD"),
        "costs": cost_table(run_all(bars), COSTS),
        "best": {
            "trades": len(best),
            "years": by_year(best),
            "dates": [str(d)[:10] for d in dates],
            "gross": [round(v, 6) for v in days["gross"]],
            "invested": [round(v, 3) for v in days["invested"]],
        },
    }


def write(path="site/results.json"):
    results = run()
    Path(path).write_text(json.dumps(results, separators=(",", ":")) + "\n")
    return results
