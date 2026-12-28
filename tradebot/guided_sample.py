"""Create a new, offline, clearly labelled synthetic paper-trading workspace."""
from __future__ import annotations

import argparse
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
import sys

from .futures import FuturesConfig
from .futures_cli import synthetic_inputs, trend_target
from .futures_data import FundingEvent, FuturesDataset, save_dataset
from .futures_paper import futures_paper_status, run_futures_paper

_DATASET = "dataset.synthetic.json"
_LEDGER = "futures-paper.sqlite"
_REPORT = "report.json"
_GUIDE = "START_HERE.md"
_STRATEGY = '{"fast":8,"slow":24,"strategy":"trend","version":1}'


def _guide(ledger, digest):
    return f"""# SYNTHETIC DEMO / BẢN MẪU MÔ PHỎNG

Không phải giá thị trường, giao dịch thật hoặc tín hiệu đầu tư.
No market data, exchange account, network requests, deposits or real orders.

## 1. Mở giao diện / Explore the dashboard

Trong thư mục nguồn đã chạy lệnh tạo bản mẫu, dùng đường dẫn của thư mục mẫu
ở chỗ `SAMPLE_DIR`:

```sh
python -m tradebot dashboard --futures-db "SAMPLE_DIR/{_LEDGER}" --port 8766
```

Mở http://127.0.0.1:8766/ trên máy này. Dừng bằng Ctrl+C.
Open that address locally to inspect the simulated positions, fills and wallet.
The dataset is historical and invented: a stale-data indicator is expected.
Do not connect this ledger to a public market watch.

## 2. Xem kết quả đã tính / Inspect computed results

| Chỉ số / Metric | Giá trị / Value |
| --- | ---: |
| Vốn ảo / Starting equity (USDT) | {ledger['initial_cash']:.2f} |
| Tài sản ảo / Final equity (USDT) | {ledger['final_equity']:.2f} |
| Thay đổi tài sản / Return | {ledger['total_return']:.2%} |
| Sụt giảm lớn nhất / Maximum drawdown | {ledger['max_drawdown']:.2%} |
| Số vị thế đã đóng / Closed positions | {ledger['closed_trades']} |
| Tổng phí / Fees | {ledger['fees_paid']:.6f} |
| Funding ròng / Net funding | {ledger['funding_net']:.6f} |

These values were computed by the same forward paper simulator used in the bot,
not supplied as target outcomes. Synthetic results cannot establish a real
strategy's expected return or guarantee a loss limit.

`{_REPORT}` contains the full ledger result and provenance.
`{_DATASET}` contains the exact invented trade/mark candles and funding:
SHA-256 `{digest}`.

## 3. Nguyên lý / How it works

- 240 hourly synthetic candles; first 24 establish warm-up. The clock is
  simulated at one second after each observed historical close.
- Fixed example: fast SMA 8 vs. slow SMA 24, 10,000 virtual USDT, 1x leverage,
  10% allocation, 5 bps fees and 5 bps adverse slippage per fill, 10% drawdown
  trigger. These illustrative parameters are not tuned or recommended.
- Signals use only bars closed by their observation; a simulated fill is
  estimated only on a strictly later eligible opening. Old marks and funding
  are validated through the normal ledger. The last requested signal may
  remain pending. No final flatten is invented.
- Run the generator again with a different, nonexistent output directory to
  start clean. The original sample and any other ledger are not overwritten.
"""


def create_sample(out):
    """Create a dedicated new directory and return its computed report.

    Never insert sample candles into an existing database. The JSON report is
    written last; a directory without it is an incomplete/failed setup.
    """
    out = Path(out)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    bars, marks, events = synthetic_inputs()
    funding = tuple(FundingEvent(e.timestamp, e.rate, e.mark_price) for e in events)
    dataset = FuturesDataset("DEMOUSDT", "1h", tuple(bars), tuple(marks), funding, "synthetic")
    save_dataset(dataset, out / _DATASET)
    digest = sha256((out / _DATASET).read_bytes()).hexdigest()
    cfg = FuturesConfig(initial_cash=10_000, leverage=1, allocation=.10, fee_bps=5,
                        slippage_bps=5, max_drawdown=.10)
    strategy = trend_target(8, 24)
    step = timedelta(hours=1)
    # Seed once with 24 bars, then observe one new bar and an immutable
    # overlap of its predecessor. No future data are passed to the ledger.
    for stop in range(24, len(dataset.trades) + 1):
        start = 0 if stop == 24 else stop - 2
        trade = dataset.trades[start:stop]
        observed = trade[-1].timestamp + step + timedelta(seconds=1)
        funding = tuple(e for e in dataset.funding
                        if trade[0].timestamp <= e.timestamp < trade[-1].timestamp + step)
        window = FuturesDataset(dataset.symbol, dataset.interval, trade,
                                dataset.marks[start:stop], funding, "synthetic")
        run_futures_paper(window, strategy, out / _LEDGER, config=cfg,
                          strategy_id=_STRATEGY, as_of=observed, require_overlap=True)
    ledger = futures_paper_status(out / _LEDGER)
    report = {"schema": "tradebot.guided-sample.v1", "money": "simulated",
              "exchange_orders": False, "network_used": False,
              "data_source": "synthetic_demo", "dataset_sha256": digest,
              "warmup_bars": 24, "total_bars": len(dataset.trades),
              "dataset_funding_events": len(dataset.funding),
              "limitation": "Historical invented inputs; not actual prices or evidence of profitability.",
              "ledger": ledger}
    with (out / _GUIDE).open("x", encoding="utf-8") as stream:
        stream.write(_guide(ledger, digest))
    staging = out / "report.json.tmp"
    with staging.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    staging.replace(out / _REPORT)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("run/guided-sample"),
                        help="must be a nonexistent directory; no overwrite")
    args = parser.parse_args(argv)
    try:
        create_sample(args.out)
    except FileExistsError:
        print("Sample output already exists. Choose a new directory; nothing was overwritten.", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"Sample creation failed: {exc}. Use a new directory for a clean retry.", file=sys.stderr)
        return 2
    print(f"SYNTHETIC / PAPER DEMO ONLY — results: {args.out / _REPORT}")
    print(f'See {args.out / _GUIDE}; use the actual sample directory in this command:')
    print('python -m tradebot dashboard --futures-db "SAMPLE_DIR/futures-paper.sqlite" --port 8766')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
