"""Local, metadata-only audit for Kraken spot OHLCVT custody; no network or replay."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import struct
import zipfile

_INTERVALS = {60, 300, 900, 3600, 14400, 43200, 86400}
_PAIR_NAMES = {"BTC/USD": ("BTCUSD", "XBTUSD", "XXBTZUSD"),
               "ETH/USD": ("ETHUSD", "XETHZUSD")}
_MAX_CSV = 64 * 1024 * 1024
_MAX_ARCHIVE = 16 * 1024**3
_MAX_LINE = 512
_MAX_MEMBERS = 50000
_MAX_DIRECTORY = 32 * 1024 * 1024
_DIGEST = re.compile(r"[a-f0-9]{64}")
_UINT = re.compile(r"[0-9]{1,12}")
_PRICE = re.compile(r"[0-9]{1,32}(?:\.[0-9]{1,32})?(?:[eE][+-]?[0-9]{1,2})?")


class AuditError(ValueError):
    """Only a controlled reason and row number; never print price rows."""


def _utc(text):
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (ValueError, AttributeError) as exc:
        raise AuditError("invalid UTC timestamp") from exc
    if value.utcoffset() != timedelta(0) or value.microsecond:
        raise AuditError("whole UTC seconds required")
    return int(value.timestamp())


def _iso(seconds):
    return None if seconds is None else datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class Plan:
    pair: str
    interval: int
    start: int
    end: int

    def __post_init__(self):
        if (self.pair not in _PAIR_NAMES or type(self.interval) is not int
                or self.interval not in _INTERVALS
                or type(self.start) is not int or type(self.end) is not int
                or self.start < 0 or self.end <= self.start
                or self.start % self.interval or self.end % self.interval):
            raise AuditError("invalid market or half-open aligned UTC interval")
        if self.end > int(datetime.now(timezone.utc).timestamp()):
            raise AuditError("future or in-progress evaluation window")


def _decimal(text):
    if not _PRICE.fullmatch(text):
        raise AuditError("invalid decimal")
    return Decimal(text)


def _row(data, number, interval):
    try:
        cols = data.rstrip(b"\r\n").decode("ascii").split(",")
        if len(cols) != 7 or not _UINT.fullmatch(cols[0]) or not _UINT.fullmatch(cols[6]):
            raise AuditError("invalid seven-field OHLCVT")
        ts, trades = int(cols[0]), int(cols[6])
        o, h, l, c, vol = map(_decimal, cols[1:6])
        if ts > 253402300799 or ts % interval or trades <= 0:
            raise AuditError("invalid bucket time or trade count")
        if min(o, h, l, c, vol) <= 0 or l > min(o, c) or h < max(o, c) or l > h:
            raise AuditError("invalid OHLC bounds or nonpositive volume")
        return ts
    except (ValueError, ArithmeticError) as exc:
        # Controlled reason only. No CSV values (including a bad cell) in output.
        raise AuditError(f"invalid archive row {number}") from exc


def _validated_hash(expected):
    if expected is not None and (not isinstance(expected, str) or not _DIGEST.fullmatch(expected)):
        raise AuditError("expected sha256 must be lowercase hex")


def _check_hash(observed, expected):
    _validated_hash(expected)
    if expected is not None and observed != expected:
        raise AuditError("data differs from expected sha256")


def _regular(path, limit):
    p = Path(path)
    st = p.lstat()
    if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= limit:
        raise AuditError("local regular file outside size limit")
    return p


def _identity(stream, limit):
    st = os.fstat(stream.fileno())
    if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= limit:
        raise AuditError("invalid opened regular file")
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def _hash_file(stream, limit):
    h = hashlib.sha256()
    size = 0
    while block := stream.read(1024 * 1024):
        size += len(block)
        if size > limit:
            raise AuditError("file exceeded size limit while reading")
        h.update(block)
    return h.hexdigest(), size


def _zip_directory_guard(stream, size):
    # Validate a bounded central directory before Python ZipFile materializes it.
    # Only single-volume archives; the official full release's split byte parts
    # must be reassembled first. Support standard and ZIP64 end records.
    max_tail = min(size, 22 + 65535)
    stream.seek(size - max_tail)
    tail = stream.read(max_tail)
    offset = tail.rfind(b"PK\x05\x06")
    if offset < 0 or len(tail)-offset < 22:
        raise AuditError("ZIP end record missing")
    _, disk, central_disk, per_disk, entries, cd_size, cd_offset, comment = struct.unpack_from(
        "<4s4H2IH", tail, offset)
    end_position = size - max_tail + offset
    if offset + 22 + comment != len(tail) or disk or central_disk:
        raise AuditError("invalid or multi-volume ZIP")
    if entries == 65535 or per_disk == 65535 or cd_size == 0xFFFFFFFF or cd_offset == 0xFFFFFFFF:
        if end_position < 20:
            raise AuditError("ZIP64 locator missing")
        stream.seek(end_position-20)
        sig, locator_disk, position, disks = struct.unpack("<4sIQI", stream.read(20))
        if sig != b"PK\x06\x07" or locator_disk or disks != 1 or position+56 > end_position-20:
            raise AuditError("invalid ZIP64 locator")
        stream.seek(position)
        record = stream.read(56)
        if len(record)!=56:
            raise AuditError("short ZIP64 record")
        sig, record_size, _, _, disk, central_disk, per_disk, entries, cd_size, cd_offset = struct.unpack(
            "<4sQ2H2I4Q", record)
        if (sig != b"PK\x06\x06" or record_size < 44 or position+12+record_size > end_position-20
                or disk or central_disk):
            raise AuditError("invalid or multi-volume ZIP64")
    if (entries != per_disk or entries > _MAX_MEMBERS or cd_size > _MAX_DIRECTORY
            or cd_offset+cd_size > end_position):
        raise AuditError("ZIP central directory exceeds bound")
    stream.seek(0)


def _member_name(name, plan):
    pure = PurePosixPath(name)
    if (pure.is_absolute() or any(part in ("..", ".") for part in pure.parts)
            or "\\" in name or "\x00" in name or ":" in name):
        raise AuditError("unsafe archive member path")
    suffix = "_" + str(plan.interval // 60) + ".csv"
    if pure.name.upper() not in {base + suffix.upper() for base in _PAIR_NAMES[plan.pair]}:
        raise AuditError("member filename does not match declared pair and interval")
    return pure.name


def _audit(stream, plan):
    digest = hashlib.sha256()
    total, size, found = 0, 0, 0
    first, last, first_file, prev = None, None, None, None
    wanted = plan.start
    gaps, longest, first_missing = 0, 0, None
    while line := stream.readline(_MAX_LINE + 1):
        total += 1
        size += len(line)
        if len(line) > _MAX_LINE or size > _MAX_CSV:
            raise AuditError("member exceeded size or line bound")
        digest.update(line)
        ts = _row(line, total, plan.interval)
        if prev is not None and ts <= prev:
            raise AuditError(f"non-increasing or duplicate timestamp at row {total}")
        if first_file is None:
            first_file = ts
        prev = ts
        if not plan.start <= ts < plan.end:
            continue
        if ts > wanted:
            count = (ts - wanted) // plan.interval
            gaps += 1
            longest = max(longest, count)
            if first_missing is None:
                first_missing = wanted
        wanted = ts + plan.interval
        if first is None:
            first = ts
        last = ts
        found += 1
    if not total:
        raise AuditError("empty member")
    if wanted < plan.end:
        count = (plan.end - wanted) // plan.interval
        gaps += 1
        longest = max(longest, count)
        if first_missing is None:
            first_missing = wanted
    expected = (plan.end - plan.start) // plan.interval
    return {"member_sha256": digest.hexdigest(), "member_bytes": size, "file_rows": total,
            "file_first_bucket_open_utc": _iso(first_file), "file_last_bucket_open_utc": _iso(prev),
            "first_window_bucket_open_utc": _iso(first), "last_window_bucket_open_utc": _iso(last),
            "window_rows": found, "expected_window_rows": expected, "missing_window_rows": expected-found,
            "missing_runs": gaps, "longest_missing_run": longest, "first_missing_bucket_utc": _iso(first_missing),
            "complete_window": found == expected}


def audit_local(plan, *, csv_path=None, archive_path=None, member=None,
                expected_archive_sha256=None, expected_member_sha256=None):
    """No network or unpack-to-path; output contains no prices or performance."""
    if (csv_path is None) == (archive_path is None):
        raise AuditError("select exactly one local CSV or ZIP")
    _validated_hash(expected_archive_sha256)
    _validated_hash(expected_member_sha256)
    archive_sha, archive_bytes = None, None
    if csv_path is not None:
        path = _regular(csv_path, _MAX_CSV)
        if member is not None or expected_archive_sha256 is not None:
            raise AuditError("archive options require a ZIP")
        file_name = _member_name(path.name, plan)
        with path.open("rb") as f:
            identity = _identity(f, _MAX_CSV)
            audit = _audit(f, plan)
            if _identity(f, _MAX_CSV) != identity:
                raise AuditError("CSV changed during audit")
    else:
        path = _regular(archive_path, _MAX_ARCHIVE)
        if not isinstance(member, str):
            raise AuditError("exact member name required")
        file_name = _member_name(member, plan)
        try:
            with path.open("rb") as raw:
                identity = _identity(raw, _MAX_ARCHIVE)
                _zip_directory_guard(raw, identity[2])
                archive_sha, archive_bytes = _hash_file(raw, _MAX_ARCHIVE)
                _check_hash(archive_sha, expected_archive_sha256)
                raw.seek(0)
                with zipfile.ZipFile(raw) as z:
                    entries = z.infolist()
                    if len(entries) > _MAX_MEMBERS:
                        raise AuditError("too many archive entries")
                    matches = [i for i in entries if i.filename == member]
                    if len(matches) != 1:
                        raise AuditError("exactly one matching archive entry required")
                    info = matches[0]
                    if (info.is_dir() or stat.S_ISLNK(info.external_attr >> 16)
                            or info.flag_bits & 1 or not 0 < info.file_size <= _MAX_CSV):
                        raise AuditError("unsafe or oversized archive member")
                    with z.open(info) as f:
                        audit = _audit(f, plan)
                    if audit["member_bytes"] != info.file_size:
                        raise AuditError("member size mismatch")
                if _identity(raw, _MAX_ARCHIVE) != identity:
                    raise AuditError("ZIP changed during audit")
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError, struct.error) as exc:
            raise AuditError("archive unreadable") from exc
    _check_hash(audit["member_sha256"], expected_member_sha256)
    return {"schema": "paper.independent-data-audit.v1", "source_claim": "kraken-spot-ohlcvt",
            "source_authenticated": False, "pair": plan.pair, "interval_seconds": plan.interval,
            "start_inclusive_utc": _iso(plan.start), "end_exclusive_utc": _iso(plan.end),
            "selected_filename": file_name, "archive_sha256": archive_sha, "archive_bytes": archive_bytes,
            "expected_archive_sha256": expected_archive_sha256,
            "expected_member_sha256": expected_member_sha256, **audit,
            "prices_exported": False, "performance_computed": False, "exchange_orders": 0}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument("--csv", type=Path)
    m.add_argument("--zip", type=Path)
    p.add_argument("--member")
    p.add_argument("--pair", required=True, choices=sorted(_PAIR_NAMES))
    p.add_argument("--interval", required=True, type=int, choices=sorted(_INTERVALS))
    p.add_argument("--start-utc", required=True)
    p.add_argument("--end-utc", required=True)
    p.add_argument("--expected-archive-sha256")
    p.add_argument("--expected-member-sha256")
    a = p.parse_args(argv)
    try:
        result = audit_local(Plan(a.pair,a.interval,_utc(a.start_utc),_utc(a.end_utc)),
                             csv_path=a.csv, archive_path=a.zip, member=a.member,
                             expected_archive_sha256=a.expected_archive_sha256,
                             expected_member_sha256=a.expected_member_sha256)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0 if result["complete_window"] else 2
    except AuditError as exc:
        print(json.dumps({"status":"invalid", "reason":str(exc), "prices_exported":False, "exchange_orders":0}))
        return 2
    except OSError:
        print('{"status":"invalid","reason":"local file unavailable","prices_exported":false,"exchange_orders":0}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
