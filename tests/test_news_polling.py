"""Explicit host news consent; no live publisher network in tests."""
import json
from datetime import datetime, timedelta, timezone
import sqlite3
import threading

import pytest

from tradebot.news_polling import NewsPolling, unprovisioned_status
from tradebot.official_news import collect, SOURCES


NOW = datetime(2026,12,28,10,tzinfo=timezone.utc)


def collector_factory(admitted, rate_clock, wall_clock):
    def fake(db,path,*,may_fetch):
        admitted.extend(may_fetch() for _ in SOURCES)
        return {"source_status":"offline","generated_at":wall_clock().isoformat()}
    return fake


def test_disabled_opt_in_rate_limit_pause_resume(tmp_path):
    now=[0.0]
    admitted=[]
    p=NewsPolling(tmp_path,every=300,clock=lambda:now[0],wall_clock=lambda:NOW,
                  collector=collector_factory(admitted,lambda:now[0],lambda:NOW),enabled=False)
    assert not p.step() and not admitted
    assert not unprovisioned_status()["provisioned"]
    assert p.set_enabled(True)["enabled"]
    assert p.step() and admitted==[True]*3
    assert not p.step() and p.status()["next_in_seconds"]==300
    p.set_enabled(False);now[0]+=299;p.set_enabled(True)
    assert not p.step() and p.status()["next_in_seconds"]==1
    now[0]+=1;assert p.step() and len(admitted)==6
    p.close()
    assert not p.step() and not p.status()["enabled"]
    with pytest.raises(ValueError):p.set_enabled(True)


def test_pause_cancels_later_source_admission_even_after_resume(tmp_path):
    calls=[]
    now=[0.]
    def test_collect(db,path,*,may_fetch):
        calls.append(may_fetch())
        poller.set_enabled(False)
        poller.set_enabled(True)
        calls.extend([may_fetch(),may_fetch()])
        return {"source_status":"partial","generated_at":NOW.isoformat()}
    poller=NewsPolling(tmp_path,clock=lambda:now[0],wall_clock=lambda:NOW,collector=test_collect)
    assert poller.step() and calls==[True,False,False]
    assert poller.status()["last_source_status"]=="partial"
    assert not poller.step()  # no immediate second cycle after resume


def test_real_collector_guard_and_paused_state(tmp_path):
    gate=[True]
    calls=[]
    def fixture(source):
        calls.append(source.key)
        gate[0]=False  # simulates opt-out after first source is admitted.
        return b'<rss version="2.0"><channel><title>Fixture</title><item><title>Sample QA notice</title><link>https://www.federalreserve.gov/newsevents/pressreleases/test.htm</link><pubDate>Mon, 28 Dec 2026 09:00:00 GMT</pubDate></item></channel></rss>'
    db=tmp_path/"news.sqlite";out=tmp_path/"news.json"
    r=collect(db,out,fetcher=fixture,clock=lambda:NOW,may_fetch=lambda:gate[0])
    assert calls==["fed"] and [s["status"] for s in r["sources"]]==["ok","offline","offline"]
    assert r["source_status"]=="partial" and r["items"][0]["is_synthetic"] is True
    r=collect(db,out,fetcher=fixture,clock=lambda:NOW,may_fetch=lambda:False)
    assert calls==["fed"] and r["source_status"]=="offline"
    assert all(s["status"]=="offline" for s in r["sources"])
    assert r["items"][0]["observed_at"]=="2026-12-28T10:00:00.000000Z"


@pytest.mark.parametrize("every",[0,299,86401,True,2.0])
def test_bounds(tmp_path,every):
    with pytest.raises(ValueError):NewsPolling(tmp_path,every=every)


def test_restart_cooldown_and_unrelated_db_refusal(tmp_path):
    folder=tmp_path/"news";folder.mkdir()
    feed=folder/"feed.json"
    feed.write_text(json.dumps({"schema_version":1,"generated_at":(NOW-timedelta(seconds=60)).isoformat(),
                                "source_status":"error","items":[]}))
    p=NewsPolling(tmp_path,clock=lambda:100.,wall_clock=lambda:NOW)
    assert p.status()["next_in_seconds"]==240
    assert not p.step()
    p.close()
    db=folder/"headlines.sqlite"
    with sqlite3.connect(db) as conn:conn.execute("CREATE TABLE paper_wallet(balance REAL)")
    with pytest.raises(ValueError,match="non-news"):NewsPolling(tmp_path)


def test_worker_threads_and_errors(tmp_path):
    called=threading.Event()
    def fail(*args,**kwargs):
        called.set()
        raise OSError("local path not available")
    p=NewsPolling(tmp_path,collector=fail,enabled=False)
    p.start()
    assert not called.wait(.1)
    p.set_enabled(True)
    assert called.wait(2)
    p.close()
    assert p.status()["last_source_status"]=="error" and not p.status()["enabled"]
    with pytest.raises(ValueError):p.start()


def test_interrupted_or_failed_attempt_keeps_archive_stale_after_restart(tmp_path):
    folder=tmp_path/"news";folder.mkdir()
    feed=folder/"feed.json"
    t=(NOW-timedelta(seconds=60)).isoformat()
    feed.write_text(json.dumps({"schema_version":1,"generated_at":t,"source_status":"ok","items":[]}))
    p=NewsPolling(tmp_path,enabled=True,clock=lambda:100.,wall_clock=lambda:NOW)
    # Advance through the previous snapshot's cooldown without sleeping.
    p.clock=lambda:400.
    def fail(db,out,*,may_fetch):
        assert p.attempt_path.exists() and may_fetch()
        raise OSError("failed before atomic publication")
    p.collector=fail
    assert p.step()
    assert p.read_snapshot()["source_status"]=="error"
    p.close()
    r=NewsPolling(tmp_path,clock=lambda:500.,wall_clock=lambda:NOW+timedelta(seconds=5))
    assert r.read_snapshot()["state"]=="error" and r.status()["next_in_seconds"]==295
    assert r.status()["last_source_status"]=="error"
    assert not r.step()
    r.close()


def test_only_one_provisioned_host_per_local_workspace(tmp_path):
    import subprocess
    import sys
    first=NewsPolling(tmp_path,enabled=False)
    try:
        with pytest.raises(ValueError,match="another host"):
            NewsPolling(tmp_path,enabled=False)
        # Real child process, same workspace: the root lock must not merely be
        # a per-Python-process/thread guard. No publisher calls are made.
        child=subprocess.run([sys.executable,"-c",
            "import sys;from tradebot.news_polling import NewsPolling;"
            "p=NewsPolling(sys.argv[1],enabled=False);p.close()",str(tmp_path)],
            capture_output=True,text=True,timeout=10)
        assert child.returncode!=0 and "another host" in child.stderr
        independent=NewsPolling(tmp_path/"other",enabled=False);independent.close()
    finally:first.close()
    second=NewsPolling(tmp_path,enabled=False);second.close()


def test_inflight_close_retains_shared_workspace_lock(tmp_path):
    entered,release=threading.Event(),threading.Event()
    def scan(db,out,*,may_fetch):
        assert may_fetch()
        entered.set()
        assert release.wait(5)
        return {"source_status":"error","generated_at":NOW.isoformat()}
    first=NewsPolling(tmp_path,collector=scan,wall_clock=lambda:NOW)
    worker=threading.Thread(target=first.step);worker.start()
    try:
        assert entered.wait(2)
        first.close()
        with pytest.raises(ValueError,match="another host"):
            NewsPolling(tmp_path,enabled=False)
    finally:release.set();worker.join(5);first.close()
    new=NewsPolling(tmp_path,enabled=False);new.close()
