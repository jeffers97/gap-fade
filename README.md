# Gap Fade

A backtest that turns $100,000 into $43.7 million, and the one assumption that makes it wrong.

**[See the results](https://jeffers97.github.io/gap-fade/)**

A gap fade bets that a stock which opens well away from yesterday's close will drift back during the day. My first version of this project claimed returns of over 100,000%. This is the rebuild: honest testing, and a paper-trading bot that uses exactly the same rules.

## What I found

- **One assumption makes the fortune.** On 164 of 721 trades in AMD, the day's prices touched both the profit target and the stop. Daily data doesn't say which came first. Assume the profit did and $100,000 becomes $43.7 million. Assume the loss did and it becomes $12,660.
- **Costs decide the rest.** The best-looking rules, picked with hindsight, stop making money at about 0.11% per side.
- **Fair testing leaves little.** When rules are chosen only on past data, the strategy made 5.6% a year at a cost of 0.05% per side and lost 6.5% a year at 0.1%.
- **It faded.** Buying gaps down paid well in 2013 and 2014, then mostly stopped.

I wouldn't trade it with real money, which is why the bot only does paper trading.

## How the test stays honest

- When a day is unclear, it counts as a loss.
- Every trade pays a cost going in and coming out.
- No stock gets more than a tenth of the account, and the account never borrows.
- Rules are chosen on two years of data, then scored on the next six months, which they have never seen.
- The backtest and the bot are tested against each other on 200 random opens, so they can't drift apart.

## What it still gets wrong

The stocks are those in the S&P 500 at the end of the period, so failed companies are missing. Trades fill at the opening price, which is hard to get in practice. Borrowing fees for shorts aren't counted. All three flatter the strategy. The data runs from February 2013 to February 2018.

## Run it

Needs Python 3.11 or newer.

```sh
pip install -e '.[bot,test]'
pytest
python -m gapfade study                 # downloads prices, writes site/results.json
python -m http.server --directory site  # then open http://localhost:8000
```

## Paper trading

Get free paper-trading keys from [Alpaca](https://alpaca.markets) and set them as `APCA_API_KEY_ID` and `APCA_API_SECRET_KEY`. Never put them in the code.

```sh
python -m gapfade scan AMD NVDA TSLA           # a few minutes after the open: list trades, send nothing
python -m gapfade scan AMD NVDA TSLA --submit  # place them in your paper account
python -m gapfade close                        # before 4pm: close what the bot opened today
```

The bot can only reach Alpaca's paper account. It risks about 0.5% per trade, attaches a target and a stop to every order, and can't enter the same stock twice in a day. It has been tested against a stand-in for Alpaca, not yet in a real paper account.

This is a research project, not financial advice.

Prices: [Plotly sample datasets](https://github.com/plotly/datasets).
