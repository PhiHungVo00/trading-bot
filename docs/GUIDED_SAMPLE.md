# Guided sample / Dùng thử bot không cần tài khoản

Run these commands from an unpacked source checkout using Python 3.11 or later,
with **no API key, exchange account, deposit, network request, or external
dependency** required.

```sh
python -m tradebot.guided_sample
python -m tradebot dashboard --futures-db run/guided-sample/futures-paper.sqlite --port 8766
```

Open http://127.0.0.1:8766/ on the same computer. The read-only dashboard supports
simulated trading history and marked equity, not order submission. Stop it
with Ctrl+C. You can use a different port if needed. A stale or historical data
label is expected.

The first command runs the bot's real forward-only paper engine over its
packaged, invented hourly candles using a fixed historical observation clock.
The sample instrument `DEMOUSDT` and source `synthetic` deliberately do not
identify an actual exchange market. The scenario chose parameters in advance:
SMA 8/24, 1× leverage, 10% allocation, 10,000 virtual USDT, 5 bps fees and 5
bps adverse slippage per fill, and a 10% drawdown trigger.

## Output

| File | Contents |
| --- | --- |
| `dataset.synthetic.json` | The 240 invented trade and mark candles and 29 invented funding events; mark series is the same as trade prices in this teaching sample. |
| `futures-paper.sqlite` | Genuine single-market paper ledger, actual computed fills, equity history and pending targets. |
| `report.json` | Full computed ledger result plus sample provenance and dataset SHA-256. |
| `START_HERE.md` | Bilingual instructions, live-calculated summary and explanation of the simulated accounting. |

For reference, the current implementation computes 17 simulated fills and 8
closed positions; final synthetic marked equity is approximately 10,049.64
USDT. It leaves the last Short open because a requested later Long transition
is not yet eligible within the dataset. These are **synthetic model
observations**, not historical-market backtest results, a trading objective, or
a forecast.

The setup refuses to overwrite existing output. To make another independent
sample, use:

```sh
python -m tradebot.guided_sample --out run/sample-2
python -m tradebot dashboard --futures-db run/sample-2/futures-paper.sqlite --port 8766
```

If setup fails, choose a new directory rather than overwriting or deleting
any existing ledger. A directory without the completed `report.json` is not
a ready sample. Do not use this ledger with the real-public-data watch mode.
Visit the built-in `python -m tradebot --help` for other paper-only modes.
