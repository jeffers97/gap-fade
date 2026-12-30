"""Command line: python -m gapfade study | scan | close"""

import argparse

from .rules import Rule


def study(_):
    from .study import write

    for row in write()["costs"]:
        print(
            f"cost {row['cost']:.3%} a side: {row['annual_return']:+7.1%} a year, "
            f"Sharpe {row['sharpe']:+.2f}, worst drop {row['worst_drop']:.0%}, "
            f"{row['rules_that_made_money']} of {row['rules']} rules made money"
        )


def scan(args):
    from .paper import PaperBroker, plan, today_in_new_york

    broker = PaperBroker()
    if not broker.is_open():
        raise SystemExit("The market is closed.")
    orders = plan(Rule(), broker.quotes(args.symbols), broker.equity(), today_in_new_york())
    if not orders:
        print("No trades today.")
    for o in orders:
        print(f"{'BUY  ' if o.side > 0 else 'SHORT'} {o.quantity:5} {o.symbol:6} target {o.target:.2f}  stop {o.stop:.2f}")
        if args.submit:
            try:
                broker.submit(o)
            except Exception as error:  # one refused order should not stop the others
                print(f"      {o.symbol} was refused: {error}")
    if orders and not args.submit:
        print("Nothing was sent. Add --submit to place these in your paper account.")


def close(_):
    from .paper import PaperBroker, today_in_new_york

    print("Closed:", ", ".join(PaperBroker().close_today(today_in_new_york())) or "nothing was open")


def main():
    parser = argparse.ArgumentParser(prog="gapfade")
    commands = parser.add_subparsers(required=True)
    commands.add_parser("study", help="run the backtest and write site/results.json").set_defaults(run=study)
    command = commands.add_parser("scan", help="list this morning's trades")
    command.add_argument("symbols", nargs="+", type=str.upper)
    command.add_argument("--submit", action="store_true", help="place them in your Alpaca paper account")
    command.set_defaults(run=scan)
    commands.add_parser("close", help="close today's positions before the bell").set_defaults(run=close)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
