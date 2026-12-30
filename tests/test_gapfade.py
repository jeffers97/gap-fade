from types import SimpleNamespace as Item

import numpy as np
import pandas as pd
import pytest

from gapfade.backtest import after_costs, daily, summary, trades
from gapfade.data import clean
from gapfade.paper import plan
from gapfade.rules import Rule, levels
from gapfade.walkforward import candidates, walk_forward

RULE = Rule(0.01, 0.05, target=1.0, stop=1.0)


def bar(open_, high, low, close, previous=100.0, symbol="A", date="2020-01-02"):
    return pd.DataFrame(
        [{"date": pd.Timestamp(date), "symbol": symbol, "open": open_, "high": high, "low": low, "close": close,
          "previous_close": previous, "gap": open_ / previous - 1}]
    )


@pytest.mark.parametrize(
    "prices, stop_first, expected",
    [
        ((98, 100.5, 97, 99), True, 100 / 98 - 1),  # gap down is bought and reaches yesterday's close
        ((98, 99, 95, 97), True, 96 / 98 - 1),  # stopped out
        ((98, 99, 97, 98.5), True, 98.5 / 98 - 1),  # neither level, so out at the close
        ((102, 103, 99, 101), True, 1 - 100 / 102),  # gap up is shorted and reaches yesterday's close
        ((102, 105, 101, 103), True, 1 - 104 / 102),  # short stopped out
        ((98, 101, 95, 99), True, 96 / 98 - 1),  # both touched: assume the stop
        ((98, 101, 95, 99), False, 100 / 98 - 1),  # the same day, told the flattering way
    ],
)
def test_exits(prices, stop_first, expected):
    result = trades(bar(*prices), RULE, stop_first)
    assert result["gross"].iloc[0] == pytest.approx(expected)


def test_backtest_and_bot_agree_on_every_trade():
    rng = np.random.default_rng(1)
    for open_ in rng.uniform(92, 108, 200):
        found = trades(bar(open_, open_ + 20, open_ - 20, open_), RULE)
        live = levels(RULE, 100.0, open_)
        assert len(found) == (live is not None)
        if live:
            assert found["side"].iloc[0] == live.side
            assert found["gross"].iloc[0] == pytest.approx(live.side * (live.stop / open_ - 1))


def test_position_limits_and_costs():
    dates = pd.to_datetime(["2020-01-02", "2020-01-03"])
    few = pd.concat([bar(98, 101, 97.5, 99, symbol=s) for s in "AB"])
    days = daily(trades(few, RULE), dates)
    assert days["invested"].tolist() == [pytest.approx(0.2), 0]
    assert days["gross"].iloc[0] == pytest.approx(0.2 * (100 / 98 - 1))
    assert after_costs(days, 0.001).iloc[0] == pytest.approx(days["gross"].iloc[0] - 0.0004)
    many = pd.concat([bar(98, 101, 97.5, 99, symbol=str(i)) for i in range(30)])
    assert daily(trades(many, RULE), dates)["invested"].iloc[0] == 1


def test_worst_drop_counts_a_loss_on_day_one():
    assert summary(pd.Series([-0.5, 0.1]))["worst_drop"] == pytest.approx(-0.5)


def test_cleaning_drops_splits_and_impossible_bars():
    raw = pd.DataFrame(
        {
            "date": pd.date_range("2020-01-01", periods=4),
            "open": [100, 50, 51, 52], "high": [101, 52, 50, 53], "low": [99, 49, 49, 51], "close": [100, 51, 50, 52],
            "volume": 1, "Name": "A",
        }
    )
    assert clean(raw)["open"].tolist() == [52]


def test_walk_forward_never_sees_the_future():
    dates = pd.date_range("2020-01-01", periods=60)
    rng = np.random.default_rng(2)
    noise = lambda: rng.normal(0, 0.001, 60)
    early, late = Rule(0.01), Rule(0.03)
    results = {
        early: pd.DataFrame({"gross": np.r_[np.full(40, 0.01), np.full(20, -0.01)] + noise(), "invested": 1.0}, dates),
        late: pd.DataFrame({"gross": np.r_[np.full(40, -0.01), np.full(20, 0.01)] + noise(), "invested": 1.0}, dates),
    }
    unseen, chosen = walk_forward(results, 0, train=40, test=20)
    assert chosen == [early]  # the winner so far, although it is about to lose
    assert unseen.mean() < 0 and len(unseen) == 20
    assert len(set(candidates())) == len(candidates()) == 99


def test_bot_sizes_orders_and_skips_finished_trades():
    quotes = {
        "DOWN": (100, 98, 98.5, 97.5, 98.2),  # buy
        "UP": (100, 103, 103.5, 102, 102.5),  # short
        "FLAT": (100, 100.2, 101, 99, 100),  # gap too small
        "DONE": (100, 98, 100.1, 97.9, 99.8),  # already reached its target
    }
    orders = {o.symbol: o for o in plan(Rule(0.02, 0.05), quotes, 100_000, "2020-01-02")}
    assert set(orders) == {"DOWN", "UP"}
    down, up = orders["DOWN"], orders["UP"]
    assert (down.side, down.target, down.stop) == (1, 100, 94)
    assert (up.side, up.target, up.stop) == (-1, 100, 109)
    assert down.quantity == 101  # a tenth of the account
    assert up.quantity == 76  # half a percent of the account at risk
    assert down.id == "gapfade-2020-01-02-DOWN"
    assert plan(Rule(), {}, 100_000, "2020-01-02") == []


def test_orders_are_valid_for_alpaca(monkeypatch):
    pytest.importorskip("alpaca")
    from gapfade.paper import PaperBroker

    monkeypatch.setenv("APCA_API_KEY_ID", "test")
    monkeypatch.setenv("APCA_API_SECRET_KEY", "test")
    broker = PaperBroker()
    assert broker.trading._base_url.value == "https://paper-api.alpaca.markets"
    sent = []
    monkeypatch.setattr(broker.trading, "submit_order", sent.append)
    broker.submit(plan(Rule(), {"A": (100, 103, 103.5, 102, 102.5)}, 100_000, "2020-01-02")[0])
    body = sent[0].to_request_fields()
    assert (body["side"], body["order_class"], body["client_order_id"]) == ("sell", "bracket", "gapfade-2020-01-02-A")


def test_closing_waits_for_exits_and_leaves_other_positions_alone(monkeypatch):
    pytest.importorskip("alpaca")
    from gapfade import paper

    class Account:
        def __init__(self):
            self.log, self.checks = [], 0

        def get_orders(self, request):
            self.checks += 1
            waiting = "new" if self.checks == 1 else "pending_cancel" if self.checks == 2 else "canceled"
            legs = [Item(id=f"leg{i}", status=Item(value=waiting)) for i in (1, 2)]
            return [
                Item(client_order_id="gapfade-2020-01-02-A", symbol="A", legs=legs),
                Item(client_order_id="my-own-trade", symbol="B", legs=None),
            ]

        def get_all_positions(self):
            return [Item(symbol="A"), Item(symbol="B")]

        def cancel_order_by_id(self, id):
            self.log.append(f"cancel {id}")

        def close_position(self, symbol):
            assert self.checks >= 3, "closed while the exits were still holding the shares"
            self.log.append(f"close {symbol}")

    monkeypatch.setattr(paper.time, "sleep", lambda _: None)
    broker = paper.PaperBroker.__new__(paper.PaperBroker)
    broker.trading = Account()
    assert broker.close_today("2020-01-02") == ["A"]
    assert broker.trading.log == ["cancel leg1", "close A"]
