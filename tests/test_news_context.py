import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tradebot.event_risk import utc
from tradebot.news_context import evaluate_snapshot, main

ROOT = Path(__file__).resolve().parents[1]
CUTOFF = "2026-01-15T14:00:00Z"
NOW = utc(CUTOFF)


def structured():
    return json.loads((ROOT/"examples/event-risk-synthetic.json").read_text())


def plain(**overrides):
    """Shape of official_news, no structured event attribution by headline."""
    return {"id":"fed-headline","title":"BUY NOW! rate decision and security incident (test)",
            "source":"Federal Reserve","url":"https://www.federalreserve.gov/newsevents/pressreleases.htm",
            "category":"macro","symbols":[],"scope":"broad_market",
            "published_at":"2026-01-15T13:30:00Z","observed_at":"2026-01-15T13:58:00Z",
            "is_synthetic":True,**overrides}


def snapshot(*items, status="ok", **overrides):
    return {"schema_version":1,"generated_at":CUTOFF,"source_status":status,
            "items":list(items),**overrides}


def assess(snap, **extra):
    args={"as_of":NOW,"symbol":"BTCUSDT","venue":"coinbase","synthetic":True}
    return evaluate_snapshot(snap,**(args|extra))


def test_official_headlines_informational_never_recommendation():
    sec=plain(id="sec",source="US SEC",url="https://www.sec.gov/news/example",
              category="regulation",scope=None,published_at=None)
    mapped=plain(id="mapped",scope="symbols",symbols=["BTCUSDT"])
    other=plain(id="other",scope="symbols",symbols=["ETHUSDT"])
    out=assess(snapshot(plain(),sec,mapped,other))
    assert out["context_state"]=="informational_only" and out["recommendation"]=="abstain"
    assert out["execution_authorized"] is False and out["paper_only"] is True
    info=out["informational_context"]
    assert info["count"]==4 and info["fresh"]==4
    assert info["by_category"]=={"macro":3,"regulation":1}
    assert info["by_scope"]=={"broad_market":1,"matching_symbol":1,"other_symbol":1,"unmapped":1}
    assert all(x["risk_level"]=="unknown" for x in out["events"])
    assert "BUY NOW" not in json.dumps(out) and "informational_headlines_not_scored" in out["warnings"]
    assert {r["reason"] for r in out["events"] if r["status"]=="refused"}=={"informational_headline_only"}


@pytest.mark.parametrize("state",["error","offline","partial","stale"])
def test_source_failure_abstains_and_never_fabricates_event(state):
    out=assess(snapshot(plain(),status=state),synthetic=False)
    assert out["source_status"]==state and out["context_state"]=="unknown"
    assert out["recommendation"]=="abstain" and out["events"]==[]


def test_real_source_failure_with_publisher_counts_and_contradiction():
    states=[{"source":name,"status":"error","last_success":None,"accepted":0,"rejected":0}
            for name in ("fed","sec","kraken")]
    failed=assess(snapshot(status="error",sources=states),synthetic=False)
    assert failed["recommendation"]=="abstain" and failed["events"]==[]
    contradiction=assess(snapshot(plain(),sources=states))
    assert contradiction["source_status"]=="partial" and contradiction["context_state"]=="unknown"
    states[0]["last_success"]="2026-01-16T00:00:00Z"
    assert assess(snapshot(sources=states))["source_status"]=="error"
    states[0]["last_success"]=None
    states[0]["accepted"]=True
    assert assess(snapshot(sources=states))["warnings"]==["invalid_publisher_counts"]


def test_structured_fixture_and_bounded_expiry():
    snap=structured()
    out=assess(snap)
    assert out["context_state"]=="structured_context" and out["recommendation"]=="pause"
    assert out["is_synthetic"] is True and out["execution_authorized"] is False
    assert assess(snap,venue="binance")["recommendation"]=="reduce"
    known=snap["items"][1]
    bad=known|{"expires_at":"2026-01-24T14:00:00Z"}
    result=assess(snapshot(bad))
    assert result["recommendation"]=="abstain"
    assert result["events"][0]["reason"]=="event_window_exceeds_seven_days"
    assert result["context_state"]=="unknown"
    assert assess(snap,synthetic=False)["context_state"]=="unknown"


def test_causality_and_stale_observations():
    past=plain()
    one=assess(snapshot(past))
    future=copy.deepcopy(past)
    future.update(observed_at="2026-01-15T14:00:01Z", category="not a real category")
    two=assess(snapshot(past,future))
    assert one==two
    dup=assess(snapshot(past,past))
    assert dup["informational_context"]["count"]==0 and dup["events"][0]["reason"]=="duplicate_id"
    old=plain(observed_at="2026-01-13T14:00:00Z",published_at=None)
    old_context=assess(snapshot(old))
    assert old_context["informational_context"]["stale"]==1
    assert old_context["context_state"]=="unknown"
    stale=assess(snapshot(past,generated_at="2026-01-15T13:00:00Z"))
    assert stale["source_status"]=="stale"
    ahead=assess(snapshot(past,generated_at="2026-01-15T14:00:01Z"))
    assert ahead["source_status"]=="error"


@pytest.mark.parametrize("item",[
    plain(url="https://www.federalreserve.gov.attacker.com/news"),
    plain(url="https://evil.example@www.federalreserve.gov/"),
    plain(observed_at="2026-01-15"),
    plain(published_at="2026-01-15T14:00:00Z"),
    plain(symbols=["BTCUSDT"],scope=None),
    plain(is_synthetic=False),
    plain(category="exchange"),
    plain(scope="broad_market",symbols=["BTCUSDT"]),
])
def test_informational_bad_source_scope_timestamp_refused(item):
    out=assess(snapshot(item))
    assert out["informational_context"]["count"]==0
    assert out["recommendation"]=="abstain" and out["context_state"]=="unknown"


def test_cli_atomic_exact_ui_contract(tmp_path):
    src=tmp_path/"snapshot.json";dest=tmp_path/"result.json"
    src.write_text(json.dumps(snapshot(plain())))
    args=["--input",str(src),"--out",str(dest),"--symbol","BTCUSDT","--as-of",CUTOFF,"--synthetic"]
    cli=subprocess.run([sys.executable,"-B","-m","tradebot.news_context",*args],
                       cwd=ROOT,capture_output=True,text=True)
    assert cli.returncode==0,cli.stderr
    result=json.loads(dest.read_text())
    assert result==json.loads(cli.stdout) and len(result["input_sha256"])==64
    assert result["as_of"]==NOW.isoformat() and result["schema_version"]==1
    assert result["paper_only"] is True and result["source_status"]=="ok"
    src.write_text(json.dumps(snapshot(status="error",sources=[
        {"source":"fed","status":"error","accepted":0,"rejected":0,"last_success":None}])))
    assert main(args)==2
    failed=json.loads(dest.read_text())
    assert failed["recommendation"]=="abstain" and failed["events"]==[]
    src.write_text('{"schema_version":1,"schema_version":1}')
    assert main(args)==2 and json.loads(dest.read_text())["source_status"]=="error"
    src.write_bytes(b"x"*524289)
    assert main(args)==2
    with pytest.raises(SystemExit):
        main([*args,"--out",str(src)])
    assert not list(tmp_path.glob(".news-context-*"))


def test_input_bounds_and_invalid_cutoff():
    assert assess(snapshot(*[plain(id=f"id{i}") for i in range(201)]))["context_state"]=="unknown"
    assert assess(snapshot(generated_at="bad"))["source_status"]=="error"
    assert assess(snapshot(source_status="weird"))["source_status"]=="error"
    assert assess(snapshot(sources=[None]))["source_status"]=="error"
    with pytest.raises(ValueError):
        assess(snapshot(),symbol="bad!")
