"""Places the strategy's trades in an Alpaca paper account. There is no live-money option."""

import os
import time
from dataclasses import dataclass
from datetime import datetime
from math import floor
from zoneinfo import ZoneInfo

from .backtest import LARGEST_POSITION
from .rules import levels

RISK_PER_TRADE = 0.005  # lose about half a percent of the account when a stop is hit
TAG = "gapfade"
WAITING = ("new", "held", "accepted", "pending_cancel")


@dataclass(frozen=True)
class Order:
    symbol: str
    side: int
    quantity: int
    target: float
    stop: float
    id: str


def plan(rule, quotes, equity, today):
    """Works out today's orders. `quotes` maps a symbol to (previous close, open, high, low, price)."""
    found = []
    for symbol, (previous_close, open_price, high, low, price) in quotes.items():
        trade = levels(rule, previous_close, open_price)
        if trade is None:
            continue
        lower, upper = sorted((trade.target, trade.stop))
        if low <= lower or high >= upper:
            continue  # the target or stop was already reached, so this trade is over
        found.append((symbol, trade, price))

    share = min(LARGEST_POSITION, 1 / len(found)) if found else 0
    orders = []
    for symbol, trade, price in found:
        by_risk = equity * RISK_PER_TRADE / abs(price - trade.stop)
        quantity = floor(min(by_risk, equity * share / price))
        if quantity > 0:
            # Alpaca refuses a repeated id, so running twice in a day cannot double a position.
            orders.append(Order(symbol, trade.side, quantity, round(trade.target, 2), round(trade.stop, 2), f"{TAG}-{today}-{symbol}"))
    return orders


class PaperBroker:
    def __init__(self):
        from alpaca.data.historical import StockHistoricalDataClient
        from alpaca.trading.client import TradingClient

        try:
            keys = os.environ["APCA_API_KEY_ID"], os.environ["APCA_API_SECRET_KEY"]
        except KeyError as missing:
            raise SystemExit(f"Set {missing} to your Alpaca paper-trading key first.") from None
        self.trading = TradingClient(*keys, paper=True)
        self.data = StockHistoricalDataClient(*keys)

    def is_open(self):
        return self.trading.get_clock().is_open

    def equity(self):
        return float(self.trading.get_account().equity)

    def quotes(self, symbols):
        from alpaca.data.requests import StockSnapshotRequest

        found = {}
        today = today_in_new_york()
        for symbol, s in self.data.get_stock_snapshot(StockSnapshotRequest(symbol_or_symbols=symbols)).items():
            day, before = s.daily_bar, s.previous_daily_bar
            if day and before and s.latest_trade and str(day.timestamp.astimezone(NEW_YORK).date()) == today:
                found[symbol] = (before.close, day.open, day.high, day.low, s.latest_trade.price)
        return found

    def submit(self, order):
        from alpaca.trading.enums import OrderClass, OrderSide, TimeInForce
        from alpaca.trading.requests import MarketOrderRequest, StopLossRequest, TakeProfitRequest

        self.trading.submit_order(
            MarketOrderRequest(
                symbol=order.symbol,
                qty=order.quantity,
                side=OrderSide.BUY if order.side > 0 else OrderSide.SELL,
                time_in_force=TimeInForce.DAY,
                order_class=OrderClass.BRACKET,
                take_profit=TakeProfitRequest(limit_price=order.target),
                stop_loss=StopLossRequest(stop_price=order.stop),
                client_order_id=order.id,
            )
        )

    def close_today(self, today):
        """Closes only the positions this bot opened today."""
        for order in self._todays_orders(today):
            waiting = [leg for leg in order.legs or [] if leg.status.value in WAITING]
            if waiting:  # the two exits are linked, so cancelling one cancels both
                self.trading.cancel_order_by_id(waiting[0].id)
        for _ in range(20):  # Alpaca will not sell shares an exit order is still holding
            orders = self._todays_orders(today)
            if not any(leg.status.value in WAITING for order in orders for leg in order.legs or []):
                break
            time.sleep(0.5)
        held = {position.symbol for position in self.trading.get_all_positions()}
        closed = sorted({order.symbol for order in orders} & held)
        for symbol in closed:
            self.trading.close_position(symbol)
        return closed

    def _todays_orders(self, today):
        from alpaca.trading.enums import QueryOrderStatus
        from alpaca.trading.requests import GetOrdersRequest

        orders = self.trading.get_orders(GetOrdersRequest(status=QueryOrderStatus.ALL, limit=500, nested=True))
        return [order for order in orders if order.client_order_id.startswith(f"{TAG}-{today}-")]


NEW_YORK = ZoneInfo("America/New_York")


def today_in_new_york():
    return str(datetime.now(NEW_YORK).date())
