import json
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from threading import Thread

import pytest

from tradebot.market_news_ui import create_server, read_news

NOW = datetime(2026,12,28,9,0,tzinfo=timezone.utc)


def stamp(offset=0):
    return (NOW+timedelta(seconds=offset)).isoformat()


def item(**overrides):
    return {"id":"first","title":"Test fixture <img src=x onerror=alert(1)>",
            "url":"https://www.sec.gov/news", "source":"Test fixture SEC",
            "category":"regulation","symbols":["BTCUSDT"],"published_at":stamp(-400),
            "observed_at":stamp(-60),"is_synthetic":False,**overrides}


def snapshot(**overrides):
    return {"schema_version":1,"generated_at":stamp(),"source_status":"ok",
            "items":[item()],**overrides}


def context(**overrides):
    return {"schema_version":1,"paper_only":True,"is_synthetic":False,"as_of":stamp(),
            "source_status":"ok","symbol":"BTCUSDT","venue":None,"recommendation":"pause",
            "events":[{"item_id":"first","status":"active","risk_level":"high","reason":"private arbitrary text"}],
            **overrides}


def write(path,data):
    path.write_text(json.dumps(data),encoding="utf-8")
    return path


def bound_context(feed, **overrides):
    return context(input_sha256=sha256(feed.read_bytes()).hexdigest(),
                   snapshot_generated_at=json.loads(feed.read_text())["generated_at"],
                   execution_authorized=False, **overrides)


def test_snapshot_empty_stale_error_and_context(tmp_path):
    feed=tmp_path/"feed.json"
    ctx=tmp_path/"context.json"
    assert read_news()["state"]=="offline"
    assert read_news(feed,now=NOW)["state"]=="offline"
    write(feed,snapshot(sources=[{"source":"fed","status":"ok","last_success":stamp(-1),"accepted":1,"rejected":0}]))
    write(ctx,context())
    legacy=read_news(feed,events_path=ctx,now=NOW)
    assert legacy["event_context"]["state"]=="unverified" and not legacy["event_context"]["items"]
    write(ctx,bound_context(feed))
    good=read_news(feed,events_path=ctx,now=NOW)
    assert good["state"]=="ok" and good["items"][0]["host"]=="www.sec.gov"
    assert good["sources"][0]["status"]=="ok"
    assert good["event_context"]["items"]["first"]=={"status":"active","risk_level":"high"}
    assert "recommendation" not in json.dumps(good) and "private arbitrary text" not in json.dumps(good)
    assert "onerror=alert" in good["items"][0]["title"]  # literal data; DOM uses textContent
    assert read_news(feed,events_path=ctx,now=NOW+timedelta(seconds=601))["state"]=="stale"
    write(ctx,bound_context(feed,as_of=stamp(-1)))
    assert read_news(feed,events_path=ctx,now=NOW)["event_context"]["state"]=="stale"
    write(ctx,bound_context(feed,is_synthetic=True))
    assert read_news(feed,events_path=ctx,now=NOW)["event_context"]["state"]=="synthetic"
    write(ctx,bound_context(feed,source_status="partial"))
    assert read_news(feed,events_path=ctx,now=NOW)["event_context"]["state"]=="partial"
    ctx.write_text("broken")
    assert read_news(feed,events_path=ctx,now=NOW)["event_context"]["state"]=="error"
    write(feed,snapshot(source_status="partial"))
    assert read_news(feed,now=NOW)["state"]=="partial"
    feed.write_text("{")
    assert read_news(feed,now=NOW)["state"]=="error"


@pytest.mark.parametrize("bad",[
    item(url="javascript:alert(1)"),
    item(url="https://foo.example.com@127.0.0.1/"),
    item(url="https://example.com:8080/"),
    item(url="https://www.sec.gov\\@evil.com/"),
    item(observed_at=stamp(1)),
    item(published_at="2026-12-28"),
    item(published_at=stamp(2)),
    item(is_synthetic=None),
    item(symbols=["<img>"]),
    item(category="weird"),
    item(title="hello\u202e"),
    item(event_at=stamp(500),expires_at=stamp(1)),
])
def test_reject_untrusted_items(tmp_path,bad):
    f=write(tmp_path/"file",snapshot(items=[bad]))
    assert read_news(f,now=NOW)["state"]=="error"


def test_explicit_synthetic_scope_and_duplicate_protection(tmp_path):
    f=tmp_path/"file"
    write(f,snapshot(items=[item(is_synthetic=True,broad_market=True,scope="broad_market",
                               event_at=stamp(600),expires_at=stamp(1200))]))
    ctx=write(tmp_path/"events",bound_context(f))
    out=read_news(f,now=NOW,events_path=ctx)
    assert out["items"][0]["is_synthetic"] and out["items"][0]["broad_market"]
    assert out["items"][0]["event_at"]==stamp(600) and not out["event_context"]["items"]
    write(f,snapshot(items=[item(),item()]))
    assert read_news(f,now=NOW)["state"]=="error"
    f.write_text('{"schema_version":1,"schema_version":1}')
    assert read_news(f,now=NOW)["state"]=="error"
    f.write_bytes(b"x"*524289)
    assert read_news(f,now=NOW)["state"]=="error"
    with pytest.raises(ValueError):
        read_news(stale_after=1)
    with pytest.raises(ValueError):
        read_news(now=datetime(2026,1,1))


def test_http_read_only_same_origin_no_secret_paths(tmp_path):
    now=datetime.now(timezone.utc)
    raw=snapshot(generated_at=now.isoformat(),items=[item(observed_at=(now-timedelta(seconds=60)).isoformat(),
                                    published_at=(now-timedelta(seconds=120)).isoformat())])
    f=write(tmp_path/"my-private-path.json",raw)
    with create_server(f,port=0) as server:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with urlopen(origin+"/news/",timeout=3) as r:
                assert "Vua Cờ Bạc" in r.read().decode()
                assert "default-src 'none'" in r.headers["Content-Security-Policy"]
            with urlopen(origin+"/news/feed",timeout=3) as r:
                out=json.load(r)
                assert out["state"]=="ok" and str(tmp_path) not in json.dumps(out)
                assert r.headers["Cache-Control"]=="no-store"
            for req,code in [
                (Request(origin+"/news/feed",headers={"Host":"evil.invalid"}),403),
                (Request(origin+"/news/feed",headers={"Origin":"https://example.org"}),403),
                (Request(origin+"/news/feed?path=/etc/passwd"),404),
                (Request(origin+"/news/feed",data=b"{}"),405),
                (Request(origin+"/news/feed",method="OPTIONS"),405),
            ]:
                with pytest.raises(HTTPError) as err:
                    urlopen(req,timeout=3)
                assert err.value.code==code
        finally:
            server.shutdown()
            thread.join()
    with pytest.raises(ValueError):
        create_server(port=-1)


def test_main_interrupt(monkeypatch,capsys):
    from tradebot import market_news_ui
    class Server:
        server_address=("127.0.0.1",8769)
        def __enter__(self):
            return self
        def __exit__(self,*args):
            return None
        def serve_forever(self):
            raise KeyboardInterrupt
    monkeypatch.setattr(market_news_ui,"create_server",lambda *a,**k:Server())
    assert market_news_ui.main([])==130
    assert "/news/" in capsys.readouterr().out

def test_source_status_contract(tmp_path):
    f=tmp_path/"file"
    publisher={"source":"fed","status":"error","last_success":stamp(-2),"accepted":0,"rejected":1}
    out=read_news(write(f,snapshot(source_status="error",items=[],sources=[publisher])),now=NOW)
    assert out["sources"]==[publisher] and out["state"]=="error"
    for sources in ([{**publisher,"source":"<img>"}],[{**publisher,"accepted":True}],
                    [{**publisher,"last_success":stamp(1)}],[publisher,publisher],["bad"],"bad"):
        assert read_news(write(f,snapshot(sources=sources)),now=NOW)["state"]=="error"


def test_context_requires_exact_current_feed_and_effective_ok(tmp_path):
    feed=write(tmp_path/"feed.json",snapshot())
    events=write(tmp_path/"events.json",bound_context(feed))
    assert read_news(feed,events_path=events,now=NOW)["event_context"]["state"]=="ok"
    # Different bytes, even same data/time/ID, cannot be dressed as verified.
    feed.write_text(feed.read_text()+"\n")
    mismatch=read_news(feed,events_path=events,now=NOW)
    assert mismatch["event_context"]["state"]=="unverified" and mismatch["event_context"]["items"]=={}
    write(events,bound_context(feed)|{"snapshot_generated_at":stamp(-1)})
    assert read_news(feed,events_path=events,now=NOW)["event_context"]["state"]=="unverified"
    write(events,bound_context(feed)|{"execution_authorized":True})
    assert read_news(feed,events_path=events,now=NOW)["event_context"]["state"]=="unverified"
    for degraded in ("error","partial","stale","offline"):
        write(feed,snapshot(source_status=degraded))
        write(events,bound_context(feed))
        report=read_news(feed,events_path=events,now=NOW)
        assert report["event_context"]["state"]==degraded and report["event_context"]["items"]=={}
    write(feed,snapshot(sources=[{"source":"fed","status":"error","last_success":None,"accepted":0,"rejected":0}]))
    write(events,bound_context(feed))
    contradictory=read_news(feed,events_path=events,now=NOW)
    assert contradictory["state"]=="partial" and contradictory["event_context"]["items"]=={}
    write(feed,snapshot())
    write(events,bound_context(feed))
    assert read_news(feed,events_path=events,now=NOW+timedelta(seconds=601))["event_context"]["state"]=="stale"


def test_http_context_binding_rejects_malicious_mismatch(tmp_path):
    now=datetime.now(timezone.utc)
    raw=snapshot(generated_at=now.isoformat(),items=[item(published_at=(now-timedelta(minutes=2)).isoformat(),
                                                observed_at=(now-timedelta(minutes=1)).isoformat())])
    feed=write(tmp_path/"local-feed.json",raw)
    events=write(tmp_path/"local-events.json",bound_context(feed,as_of=now.isoformat()))
    with create_server(feed,events_path=events,port=0) as server:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{server.server_address[1]}"
        try:
            def get():
                with urlopen(origin+"/news/feed",timeout=3) as response:
                    return json.load(response)
            assert get()["event_context"]["items"]["first"]["risk_level"]=="high"
            write(events,bound_context(feed,as_of=now.isoformat())|{"input_sha256":"0"*64,
                   "events":[{"item_id":"first","status":"active","risk_level":"critical"}]})
            assert get()["event_context"]["state"]=="unverified" and get()["event_context"]["items"]=={}
            write(feed,{**raw,"source_status":"error"})
            write(events,bound_context(feed,as_of=now.isoformat()))
            degraded=get()
            assert degraded["state"]=="error" and degraded["event_context"]["state"]=="error"
            assert degraded["event_context"]["items"]=={}
            # Escaped surrogate from hostile JSON must not crash UTF-8 output.
            write(feed,{**raw,"items":[{**raw["items"][0],"title":"bad \ud800 text"}]})
            assert get()["state"]=="error" and not get()["items"]
        finally:
            server.shutdown()
            thread.join()
