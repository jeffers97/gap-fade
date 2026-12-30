"""The strategy itself. The backtest and the bot both use this file, so they cannot drift apart."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    """Bet that a stock which opens away from yesterday's close moves back toward it."""

    min_gap: float = 0.02  # smallest opening gap to trade, as a fraction of yesterday's close
    max_gap: float = 0.05  # largest gap; bigger ones usually carry real news
    target: float = 1.0  # take profit after this share of the gap has closed
    stop: float = 2.0  # give up once the price moves this many gaps the wrong way


@dataclass(frozen=True)
class Levels:
    side: int  # 1 buys a gap down, -1 shorts a gap up
    target: float
    stop: float


def levels(rule, previous_close, open_price):
    """Returns the trade for one stock this morning, or None when the gap is out of range."""
    distance = open_price - previous_close
    if not rule.min_gap <= abs(distance) / previous_close <= rule.max_gap:
        return None
    side = -1 if distance > 0 else 1
    return Levels(side, open_price - distance * rule.target, open_price + distance * rule.stop)
