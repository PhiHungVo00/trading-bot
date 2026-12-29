"""Offline point-in-time CFTC Traders in Financial Futures positioning."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timezone
from hashlib import sha256
from io import StringIO
from pathlib import Path
import re
from types import MappingProxyType
from typing import Iterable, Mapping

CFTC_SOURCE = "https://publicreporting.cftc.gov/stories/s/TFF-Futures-Only/98ig-3k9y/"

_CONTRACT = "cftc_contract_market_code"
_DATE = "report_date_as_yyyy_mm_dd"
_OPEN_INTEREST = "open_interest_all"
_LONG = "lev_money_positions_long_all"
_SHORT = "lev_money_positions_short_all"
_REPORT_TYPE = "futonly_or_combined"
_REQUIRED_COLUMNS = {_CONTRACT, _DATE, _OPEN_INTEREST, _LONG, _SHORT, _REPORT_TYPE}


@dataclass(frozen=True, slots=True)
class CotPosition:
    open_interest: int | None
    leveraged_long: int | None
    leveraged_short: int | None

    @property
    def leveraged_net_share(self) -> float | None:
        """Return (long − short) / open interest, or None when undefined."""
        if not self.open_interest or self.leveraged_long is None or self.leveraged_short is None:
            return None
        return (self.leveraged_long - self.leveraged_short) / self.open_interest


@dataclass(frozen=True, slots=True)
class CotRelease:
    report_as_of: date
    available_at: datetime
    release_evidence: str
    source_sha256: str
    positions: Mapping[str, CotPosition]


@dataclass(frozen=True, slots=True)
class CotObservation:
    position: CotPosition
    report_as_of: date
    available_at: datetime
    release_evidence: str
    source_sha256: str


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("COT timestamps must be timezone-aware datetimes")
    return value.astimezone(timezone.utc)


def _report_date(value: str) -> date:
    value = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:T00:00:00(?:\.0{1,6})?)?", value):
        return date.fromisoformat(value[:10])
    return datetime.strptime(value, "%m/%d/%Y").date()


def _count(value: str) -> int | None:
    value = value.strip()
    if not value:
        return None
    if not re.fullmatch(r"[0-9]+", value):
        raise ValueError("position counts must be nonnegative integers or blank")
    return int(value)


def load_cot_release(
    path: str | Path,
    *,
    report_as_of: date,
    available_at: datetime,
    release_evidence: str,
    expected_sha256: str,
) -> CotRelease:
    """Load one dated release from a local PRE TFF Futures Only CSV export.

    Supply evidence and a digest for the exact vintage. The importer checks the
    digest and timestamp format. The caller verifies that the evidence proves
    the vintage was public by available_at.
    """
    available_at = _utc(available_at)
    if type(report_as_of) is not date or available_at.date() <= report_as_of:
        raise ValueError("COT availability must follow the report-as-of date")
    if not release_evidence.strip():
        raise ValueError("COT release evidence is required")

    raw = Path(path).read_bytes()
    source_sha256 = sha256(raw).hexdigest()
    if source_sha256 != expected_sha256.lower():
        raise ValueError("COT CSV SHA-256 does not match the expected digest")

    reader = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = [name.strip().casefold() for name in next(reader, [])]
    if not _REQUIRED_COLUMNS.issubset(header) or len(set(header)) != len(header):
        raise ValueError("COT CSV must have unambiguous TFF Futures Only headers")
    columns = {name: header.index(name) for name in _REQUIRED_COLUMNS}
    positions = {}
    for row in reader:
        if not row:
            continue
        try:
            if len(row) != len(header):
                raise ValueError("row width does not match header")
            if row[columns[_REPORT_TYPE]].strip().casefold() != "futonly":
                raise ValueError("expected a Futures Only row")
            if _report_date(row[columns[_DATE]]) != report_as_of:
                continue
            contract = row[columns[_CONTRACT]].strip()
            if not re.fullmatch(r"[A-Z0-9]{6}", contract):
                raise ValueError("invalid CFTC contract market code")
            if contract in positions:
                raise ValueError(f"duplicate CFTC contract market code {contract}")

            open_interest = _count(row[columns[_OPEN_INTEREST]])
            long = _count(row[columns[_LONG]])
            short = _count(row[columns[_SHORT]])
            if open_interest is not None and max(long or 0, short or 0) > open_interest:
                raise ValueError("a position count exceeds open interest")
            positions[contract] = CotPosition(open_interest, long, short)
        except ValueError as exc:
            raise ValueError(f"COT CSV line {reader.line_num}: {exc}") from exc

    return CotRelease(
        report_as_of, available_at, release_evidence.strip(), source_sha256,
        MappingProxyType(positions),
    )


def position_at(
    releases: Iterable[CotRelease],
    *,
    contract_market_code: str,
    report_as_of: date,
    decision_at: datetime,
) -> CotObservation | None:
    """Return the exact contract and report date visible at the decision time."""
    decision_at = _utc(decision_at)
    visible = {}
    for release in releases:
        if release.report_as_of != report_as_of or release.available_at > decision_at:
            continue
        if release.available_at in visible:
            if release != visible[release.available_at]:
                raise ValueError("conflicting COT releases at the same availability time")
        visible[release.available_at] = release

    if not visible:
        return None
    release = visible[max(visible)]
    position = release.positions.get(contract_market_code)
    if position is None:
        return None
    return CotObservation(
        position, report_as_of, release.available_at, release.release_evidence, release.source_sha256,
    )
