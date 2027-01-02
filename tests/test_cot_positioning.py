from datetime import date, datetime, timedelta, timezone
from hashlib import sha256

import pytest

from tradebot.cot_positioning import load_cot_release, position_at


REPORT = date(2026, 3, 10)
DELAYED = datetime.fromisoformat("2026-03-16T15:30:00-04:00")
CORRECTION = DELAYED + timedelta(days=1)
CODE = "0TEST1"
OTHER_CODE = "0TEST2"
HEADER = (
    "Report_Date_as_YYYY_MM_DD,CFTC_Contract_Market_Code,Open_Interest_All,"
    "Lev_Money_Positions_Long_All,Lev_Money_Positions_Short_All,FutOnly_or_Combined"
)
ROW = f"2026-03-10T00:00:00.000,{CODE},100,40,25,FutOnly"


def load(tmp_path, rows=(ROW,), header=HEADER, **overrides):
    raw = ("\ufeff" + "\r\n".join((header, *rows)) + "\r\n").encode()
    path = tmp_path / "release.csv"
    path.write_bytes(raw)
    arguments = {
        "report_as_of": REPORT,
        "available_at": DELAYED,
        "release_evidence": "Synthetic release log for this vintage",
        "expected_sha256": sha256(raw).hexdigest(),
    }
    return load_cot_release(path, **(arguments | overrides))


def observation(releases, when=DELAYED, code=CODE, report=REPORT):
    return position_at(
        releases, contract_market_code=code, report_as_of=report, decision_at=when,
    )


def test_exact_release_time_and_contract_code(tmp_path):
    release = load(tmp_path, (
        ROW,
        "",
        f"03/10/2026,{OTHER_CODE},200,50,80,FutOnly",
        f"2026-03-03,{CODE},200,10,50,FutOnly",
    ))

    normal_friday = datetime.fromisoformat("2026-03-13T15:30:00-04:00")
    assert observation([release], normal_friday) is None
    assert observation([release], DELAYED - timedelta(microseconds=1)) is None

    row = observation([release])
    assert row.report_as_of == REPORT
    assert row.available_at.isoformat() == "2026-03-16T19:30:00+00:00"
    assert row.release_evidence == "Synthetic release log for this vintage"
    assert row.source_sha256 == sha256((tmp_path / "release.csv").read_bytes()).hexdigest()
    assert row.position.leveraged_net_share == 0.15
    assert observation([release], code=OTHER_CODE).position.leveraged_net_share == -0.15
    assert observation([release], code="0TEST3") is None
    assert observation([release], report=date(2026, 3, 11)) is None


def test_revision_and_late_older_report_are_causal(tmp_path):
    initial = load(tmp_path)
    revised = load(
        tmp_path, (f"2026-03-10,{CODE},100,10,30,FutOnly",), available_at=CORRECTION,
        release_evidence="Synthetic correction log",
    )
    other_report = load(
        tmp_path, (f"2026-03-03,{CODE},100,80,10,FutOnly",), report_as_of=date(2026, 3, 3),
        available_at=CORRECTION + timedelta(hours=1),
    )
    releases = [other_report, revised, initial, initial]

    assert observation(releases, CORRECTION - timedelta(microseconds=1)) == observation([initial])
    corrected = observation(releases, CORRECTION + timedelta(hours=2))
    assert corrected.position.leveraged_net_share == -0.2
    assert corrected.source_sha256 != initial.source_sha256
    assert corrected.release_evidence == "Synthetic correction log"


def test_same_instant_conflict_only_matters_once_visible(tmp_path):
    original = load(tmp_path, available_at=CORRECTION)
    conflict = load(tmp_path, (f"2026-03-10,{CODE},100,10,50,FutOnly",), available_at=CORRECTION)
    releases = [original, conflict]

    assert observation(releases) is None
    with pytest.raises(ValueError, match="conflicting"):
        observation(releases, CORRECTION)


@pytest.mark.parametrize(("interest", "long", "short", "expected"), [
    ("100", "", "10", None),
    ("100", "10", "", None),
    ("0", "0", "0", None),
    ("", "0", "0", None),
    ("100", "0", "0", 0.0),
])
def test_missing_values_stay_unknown(tmp_path, interest, long, short, expected):
    revised = load(tmp_path, (f"2026-03-10,{CODE},{interest},{long},{short},FutOnly",))
    assert observation([revised]).position.leveraged_net_share == expected


def test_latest_release_without_contract_has_no_older_fallback(tmp_path):
    initial = load(tmp_path)
    revised = load(tmp_path, (f"2026-03-10,{OTHER_CODE},100,20,8,FutOnly",), available_at=CORRECTION)
    assert observation([initial, revised]) is not None
    assert observation([initial, revised], CORRECTION) is None


@pytest.mark.parametrize(("overrides", "match"), [
    ({"available_at": DELAYED.replace(tzinfo=None)}, "timezone-aware"),
    ({"available_at": datetime(2026, 3, 10, 12, tzinfo=timezone.utc)}, "follow"),
    ({"report_as_of": "2026-03-10"}, "follow"),
    ({"release_evidence": " "}, "evidence"),
    ({"expected_sha256": "0" * 64}, "SHA-256"),
    ({"header": HEADER.replace("Open_Interest_All", "Wrong")}, "headers"),
    ({"header": HEADER + ",Open_Interest_All"}, "headers"),
])
def test_reject_invalid_provenance_and_headers(tmp_path, overrides, match):
    with pytest.raises(ValueError, match=match):
        load(tmp_path, **overrides)


@pytest.mark.parametrize(("rows", "match"), [
    ((ROW, ROW), "duplicate"),
    ((ROW.replace("FutOnly", "Combined"),), "Futures Only row"),
    ((ROW.replace(CODE, "123"),), "contract market code"),
    ((ROW.replace(",40,", ",-1,"),), "nonnegative integers"),
    ((ROW.replace(",40,", ",101,"),), "exceeds open interest"),
    ((ROW.replace(",25,", ","),), "row width"),
    ((ROW.replace("2026-03-10", "2026-02-30"),), "COT CSV line 2"),
])
def test_reject_malformed_rows(tmp_path, rows, match):
    with pytest.raises(ValueError, match=match):
        load(tmp_path, rows)


def test_naive_decision_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        observation([], DELAYED.replace(tzinfo=None))
