"""Write deterministic synthetic development and holdout datasets for the gate."""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tradebot.candidate_gate import dataset_fingerprint
from tradebot.futures_data import FundingEvent, FuturesDataset, save_dataset
from tradebot.models import Candle

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
DAY = timedelta(days=1)
BOUNDARY = 164
STOP = (datetime(2024, 9, 1, tzinfo=timezone.utc) - START).days


def fixture(first, stop):
    candles, funding = [], []
    for i in range(first, stop):
        phase = i % 20
        price = 100 + 4 * min(phase, 20 - phase)
        stamp = START + i * DAY
        candles.append(Candle(stamp, price, price + 1, price - 1, price, 10))
        funding.append(FundingEvent(stamp + DAY / 2, .0001, price))
    return FuturesDataset("SYNTHUSDT", "1d", tuple(candles), tuple(candles), tuple(funding), "synthetic")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir()
    holdout = fixture(BOUNDARY, STOP)
    save_dataset(fixture(0, BOUNDARY), args.directory / "development.json")
    save_dataset(holdout, args.directory / "holdout.json")
    print(dataset_fingerprint(holdout))


if __name__ == "__main__":
    main()
