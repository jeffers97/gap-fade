"""Chooses rules on past data only, then scores them on data they have never seen."""

from itertools import product

import pandas as pd

from .backtest import after_costs, daily, summary, trades
from .rules import Rule

TRAIN_DAYS = 504  # two years to choose a rule
TEST_DAYS = 126  # six months to live with it


def candidates():
    sizes = [(low, high) for low, high in product((0.005, 0.01, 0.02, 0.03), (0.03, 0.05, 0.10)) if high > low]
    return [Rule(low, high, t, s) for (low, high), t, s in product(sizes, (0.5, 1.0, 1.5), (0.5, 1.0, 2.0))]


def run_all(bars, rules=None):
    """Every rule's daily results, so that costs can be varied without repeating the backtest."""
    dates = pd.DatetimeIndex(sorted(bars["date"].unique()))
    return {rule: daily(trades(bars, rule), dates) for rule in rules or candidates()}


def walk_forward(results, cost, train=TRAIN_DAYS, test=TEST_DAYS):
    """Returns the unseen-data returns joined together, and the rule used in each window."""
    returns = pd.DataFrame({i: after_costs(days, cost) for i, days in enumerate(results.values())})
    rules = list(results)
    pieces, chosen = [], []
    for start in range(train, len(returns), test):
        past = returns.iloc[start - train : start]
        best = (past.mean() / past.std()).idxmax()
        pieces.append(returns[best].iloc[start : start + test])
        chosen.append(rules[best])
    return pd.concat(pieces), chosen


def cost_table(results, costs):
    rows = []
    for cost in costs:
        unseen, _ = walk_forward(results, cost)
        winners = int(sum(after_costs(days, cost).mean() > 0 for days in results.values()))
        rows.append({"cost": cost, "rules_that_made_money": winners, "rules": len(results), **summary(unseen)})
    return rows
