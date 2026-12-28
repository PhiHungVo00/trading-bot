"""Connect a local normalized news snapshot to paper-only structured event risk."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from .event_risk import (
    ID_PATTERN, SYMBOL_PATTERN, VENUE_PATTERN, Policy, evaluate, matches,
    official_host, report, reject_constant, unique_object, utc,
)

VERSION = "tradebot.news-context.v1"
MAX_BYTES = 512 * 1024
MAX_ITEMS = 200
MAX_EVENT_DURATION = timedelta(days=7)
STATES = ("ok", "partial", "stale", "offline", "error")
CATEGORIES = ("market", "exchange", "regulation", "security", "macro", "protocol", "other")
PUBLIC_HOST_CATEGORIES = {
    "www.federalreserve.gov": {"macro"}, "www.bls.gov": {"macro"},
    "www.sec.gov": {"regulation"}, "status.kraken.com": {"exchange"},
    "status.coinbase.com": {"exchange","security"}, "blog.ethereum.org": {"protocol","security"},
}
EVENT_FIELDS = ("event_type", "event_at", "expires_at")


def _bounded_read(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError("snapshot exceeds 512 KiB")
    obj = json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant)
    return obj, sha256(raw).hexdigest()


def _empty(as_of, symbol, venue, synthetic, policy):
    base = report(as_of=as_of, symbol=symbol, venue=venue, synthetic=synthetic, policy=policy)
    return {**base, "adapter":VERSION, "context_state":"unknown",
            "snapshot_generated_at":None, "input_sha256":None, "source_status":"error",
            "informational_context":{"count":0,"fresh":0,"stale":0,"by_category":{},"by_scope":{},"items":[]},
            "execution_authorized":False}


def _unknown(base, state, warning):
    return {**base,"source_status":state,"context_state":"unknown",
            "recommendation":"abstain","events":[],"warnings":[warning]}


def _source_state(snapshot, generated):
    state = snapshot.get("source_status")
    if state not in STATES:
        return "error", "invalid_source_status"
    publishers = snapshot.get("sources", [])
    if not isinstance(publishers,list) or len(publishers)>32:
        return "error", "invalid_publisher_states"
    seen = set()
    for pub in publishers:
        if (not isinstance(pub,dict) or not matches(VENUE_PATTERN,pub.get("source"))
                or pub["source"] in seen or pub.get("status") not in STATES):
            return "error", "invalid_publisher_states"
        seen.add(pub["source"])
        last = pub.get("last_success")
        try:
            if last is not None and utc(last)>generated:
                raise ValueError
        except ValueError:
            return "error","invalid_publisher_timestamp"
        if any(type(pub.get(k)) is not int or not 0<=pub[k]<=100000 for k in ("accepted","rejected")):
            return "error","invalid_publisher_counts"
    # A contradictory top-level "ok" cannot override known per-source failure.
    if state=="ok" and any(p["status"]!="ok" for p in publishers):
        return "partial","publisher_states_contradict_snapshot"
    return state, None


def _scope(item, symbol):
    scope, symbols = item.get("scope"),item.get("symbols")
    if (not isinstance(symbols,list) or len(symbols)>40
            or not all(matches(SYMBOL_PATTERN,s) for s in symbols)
            or len(set(symbols))!=len(symbols)):
        return None
    if scope=="broad_market" and not symbols:
        return "broad_market"
    if scope=="symbols" and symbols:
        return "matching_symbol" if symbol in symbols else "other_symbol"
    # A collector may know topic/source but not explicitly map affected assets.
    # Do not guess market impact from the headline, name or venue.
    if scope is None and not symbols:
        return "unmapped"
    return None


def _informational(item, observed, generated, as_of, symbol, synthetic, policy):
    if observed is None or observed > generated or item.get("is_synthetic") is not synthetic:
        return None
    try:
        published = None if item.get("published_at") is None else utc(item["published_at"])
    except ValueError:
        return None
    if published is not None and published > observed:
        return None
    ident, category = item.get("id"),item.get("category")
    host = official_host(item.get("url"))
    if (not matches(ID_PATTERN,ident) or category not in CATEGORIES
            or host not in PUBLIC_HOST_CATEGORIES or category not in PUBLIC_HOST_CATEGORIES[host]):
        return None
    scope = _scope(item,symbol)
    if scope is None:
        return None
    age=(as_of-observed).total_seconds()
    return {"item_id":ident,"category":category,"publisher_host":host,
            "freshness":"stale" if age>policy.max_observation_age_seconds else "fresh",
            "observation_age_seconds":age,
            "scope":scope,"published_at":None if published is None else published.isoformat(),
            "observed_at":observed.isoformat(),"risk_level":"unknown",
            "status":"informational_only"}


def _oversized_window(item, observed):
    try:
        event, expires = utc(item.get("event_at")),utc(item.get("expires_at"))
    except ValueError:
        return False  # original evaluator rejects malformed event fields
    return expires-max(event,observed or event)>MAX_EVENT_DURATION


def evaluate_snapshot(snapshot, *, as_of, symbol, venue=None, synthetic=False,
                      policy=Policy(), input_sha256=None):
    """Bound source context; score only explicit verified-scope event metadata.

    The headline text never participates. Past official RSS headlines without
    structured event attributes count as informational with unknown impact.
    Only event_risk's existing allowlisted structured rules can issue a paper
    caution; the output cannot authorize or change an execution.
    """
    if (not isinstance(as_of,datetime) or as_of.utcoffset()!=timedelta(0)
            or not matches(SYMBOL_PATTERN,symbol)
            or (venue is not None and not matches(VENUE_PATTERN,venue))
            or type(synthetic) is not bool or not isinstance(policy,Policy)):
        raise ValueError("invalid evaluation identity, cutoff or policy")
    base = _empty(as_of,symbol,venue,synthetic,policy)
    base["input_sha256"] = input_sha256
    if (not isinstance(snapshot,dict) or type(snapshot.get("schema_version")) is not int
            or snapshot["schema_version"]!=1 or not isinstance(snapshot.get("items"),list)
            or len(snapshot["items"])>MAX_ITEMS):
        return _unknown(base,"error","invalid_snapshot_schema")
    try:
        generated=utc(snapshot.get("generated_at"))
    except ValueError:
        return _unknown(base,"error","invalid_snapshot_timestamp")
    base["snapshot_generated_at"]=generated.isoformat()
    if generated > as_of:
        return _unknown(base,"error","snapshot_after_cutoff")
    state,reason=_source_state(snapshot,generated)
    if reason:
        return _unknown(base,state,reason)
    if state!="ok":
        return _unknown(base,state,"source_unavailable_or_incomplete")
    if as_of-generated>timedelta(seconds=policy.max_snapshot_age_seconds):
        return _unknown(base,"stale","snapshot_stale")
    # Preserve chronological replay: a later observation cannot create a
    # duplicate ID, change prior status counts, or influence risk at cutoff.
    visible=[]
    for item in snapshot["items"]:
        try:
            observed=utc(item.get("observed_at")) if isinstance(item,dict) else None
        except ValueError:
            observed=None
        if observed is None or observed<=as_of:
            visible.append((item,observed))
    ids=Counter(item["id"] for item,_ in visible
                if isinstance(item,dict) and matches(ID_PATTERN,item.get("id")))
    prepared, info, bounded=[],[],set()
    for item,observed in visible:
        if not isinstance(item,dict):
            prepared.append(item)
            continue
        ident=item.get("id")
        if any(k in item for k in EVENT_FIELDS):
            if matches(ID_PATTERN,ident) and ids[ident]==1 and _oversized_window(item,observed):
                # Force conservative refusal while preserving the original
                # evaluator's timestamp/scope validation and duplicate logic.
                prepared.append({**item,"event_type":None})
                bounded.add(ident)
            else:
                prepared.append(item)
        else:
            prepared.append(item)
            if matches(ID_PATTERN,ident) and ids[ident]==1:
                row=_informational(item,observed,generated,as_of,symbol,synthetic,policy)
                if row is not None:
                    info.append(row)
    result=evaluate({**snapshot,"items":prepared},as_of=as_of,symbol=symbol,venue=venue,
                    synthetic=synthetic,policy=policy)
    informational_ids={row["item_id"] for row in info}
    for row in result["events"]:
        if row["status"]=="refused" and row["item_id"] in informational_ids:
            row["reason"]="informational_headline_only"
        elif row["status"]=="refused" and row["item_id"] in bounded:
            row["reason"]="event_window_exceeds_seven_days"
    qualified=any(row["status"] in ("active","scheduled") and row["score"]
                  for row in result["events"])
    fresh=sum(r["freshness"]=="fresh" for r in info)
    if info:
        if ("event_metadata_refused" in result["warnings"] and
                not any(row["status"]=="refused" and row["reason"]!="informational_headline_only"
                        for row in result["events"])):
            result["warnings"].remove("event_metadata_refused")
        result["warnings"].append("informational_headlines_not_scored")
    summary={"count":len(info),"fresh":fresh,"stale":len(info)-fresh,"by_category":dict(sorted(Counter(r["category"] for r in info).items())),
             "by_scope":dict(sorted(Counter(r["scope"] for r in info).items())),
             "items":sorted(info,key=lambda r:r["item_id"])}
    return {**base,**result,"context_state":"structured_context" if qualified else
            "informational_only" if fresh else "unknown","informational_context":summary}


def _atomic(path, result):
    data=json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n"
    if len(data.encode())>MAX_BYTES:
        raise ValueError("context report exceeds 512 KiB")
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,
                                         prefix=".news-context-",delete=False) as stream:
            temporary=Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary,path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--symbol",required=True)
    parser.add_argument("--venue")
    parser.add_argument("--as-of",help="explicit UTC cutoff for replay; defaults to current UTC")
    parser.add_argument("--synthetic",action="store_true")
    args=parser.parse_args(argv)
    try:
        as_of=utc(args.as_of) if args.as_of else datetime.now(timezone.utc)
        if not matches(SYMBOL_PATTERN,args.symbol) or (args.venue is not None and not matches(VENUE_PATTERN,args.venue)):
            raise ValueError("invalid market identity")
        if args.input.resolve()==args.out.resolve() or (args.input.exists() and args.out.exists() and args.input.samefile(args.out)):
            raise ValueError("input and context output must differ")
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
    base=_empty(as_of,args.symbol,args.venue,args.synthetic,Policy())
    code=0
    try:
        snapshot,digest=_bounded_read(args.input)
        result=evaluate_snapshot(snapshot,as_of=as_of,symbol=args.symbol,venue=args.venue,
                                 synthetic=args.synthetic,input_sha256=digest)
    except (ValueError,TypeError,RecursionError,OSError):
        result=_unknown(base,"error","snapshot_unavailable_or_invalid")
        code=2
    if result["source_status"]=="error":
        code=2
    try:
        _atomic(args.out,result)
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,sort_keys=True,allow_nan=False))
    return code


if __name__=="__main__":
    raise SystemExit(main())
