"""Opt-in local official news collection; no trading decisions or credentials."""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sqlite3
from threading import Condition, Thread
import time

from .official_news import MIN_POLL, collect, _atomic
from .market_news_ui import read_news


def _utc_now():
    return datetime.now(timezone.utc)


def _safe_paths(root):
    """Use only a dedicated news folder, never a user ledger or redirected file."""
    folder = Path(root) / "news"
    paths = (folder / "headlines.sqlite", folder / "feed.json",
             folder / "incomplete-poll.json", folder / "host-lock.sqlite")
    if folder.is_symlink() or any(p.is_symlink() for p in paths):
        raise ValueError("news workspace must not be redirected by symlinks")
    folder.mkdir(parents=True, exist_ok=True)
    db = paths[0]
    if db.exists():
        with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True)) as conn:
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if tables - {"headlines", "publishers"}:
            raise ValueError("refusing to reuse a non-news database")
    for i, left in enumerate(paths):
        if left.exists() and any(right.exists() and left.samefile(right) for right in paths[i+1:]):
            raise ValueError("news files must differ")
    return paths


def _workspace_lock(path):
    """A portable SQLite write lock is held by the one provisioned host.

    It is separate from the archive so readers/capture do not block it.
    Closing the owning process releases the OS-backed SQLite lock.
    """
    conn = None
    try:
        conn = sqlite3.connect(path, timeout=0, check_same_thread=False)
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone() is not None:
            raise ValueError("news workspace lock must be a dedicated empty database")
        return conn
    except sqlite3.Error as exc:
        if conn is not None:
            conn.close()
        if getattr(exc, "sqlite_errorcode", 0) & 0xff in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise ValueError("another host owns this news workspace") from None
        raise ValueError("news workspace lock unavailable") from None
    except ValueError:
        if conn is not None:
            conn.close()
        raise


def _incomplete(path, now):
    """A crash during collection is an incomplete attempt, never fresh data."""
    try:
        with path.open("rb") as stream:
            data = json.loads(stream.read(1024))
        stamp = datetime.fromisoformat(data["at"])
        if stamp.utcoffset() is None or stamp > now:
            raise ValueError("invalid attempt timestamp")
        return stamp.astimezone(timezone.utc).isoformat()
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        # Corrupt/unreadable state cannot certify a finished attempt.
        return now.isoformat()


def unprovisioned_status():
    return {"provisioned": False, "enabled": False, "running": False,
            "interval_seconds": None, "next_in_seconds": None,
            "last_source_status": None, "last_checked_at": None}


class NewsPolling:
    """One bounded worker in an explicitly provisioned paired host process.

    A pause cancels admission of later publisher requests for that cycle.
    A request already admitted before pause may complete. Resume retains the
    rate-limit deadline; it never starts an extra fetch cycle immediately.
    """

    def __init__(self, root, *, every=MIN_POLL, clock=time.monotonic, wall_clock=_utc_now,
                 collector=collect, enabled=True):
        if type(every) is not int or not MIN_POLL <= every <= 86400:
            raise ValueError("news interval must be 300–86400 seconds")
        if type(enabled) is not bool:
            raise ValueError("expected explicit news-enabled flag")
        self.interval, self.clock, self.wall_clock = every, clock, wall_clock
        self.collector = collector
        self.db_path, self.feed_path, self.attempt_path, lock_path = _safe_paths(root)
        self.condition = Condition()
        self.enabled, self.running, self.closed, self.epoch = enabled, False, False, 0
        self.thread = None
        self.workspace_lock = _workspace_lock(lock_path)
        try:
            # Retain the observed cooldown across ordinary process restarts.
            snapshot = read_news(self.feed_path, now=self.wall_clock())
            self.last_checked_at = snapshot["generated_at"]
            self.last_source_status = snapshot["source_status"] if self.last_checked_at else None
            last_age = snapshot["age_seconds"]
            if self.feed_path.exists():
                remaining = every if last_age is None else max(0, every-last_age)
            else:
                remaining = 0
            self.last_poll_failed_at = _incomplete(self.attempt_path, self.wall_clock())
            if self.last_poll_failed_at is not None:
                self.last_checked_at, self.last_source_status = self.last_poll_failed_at, "error"
                elapsed = (self.wall_clock()-datetime.fromisoformat(self.last_poll_failed_at)).total_seconds()
                remaining = max(remaining, every-max(0, elapsed))
            self.deadline = self.clock() + remaining
        except Exception:
            self.workspace_lock.close()
            raise

    def _release_locked(self):
        if self.workspace_lock is not None:
            self.workspace_lock.close()
            self.workspace_lock = None

    def _status_locked(self):
        return {"provisioned": True, "enabled": self.enabled and not self.closed,
                "running": self.running, "interval_seconds": self.interval,
                "next_in_seconds": (max(0, math.ceil(self.deadline-self.clock()))
                                    if self.enabled and not self.closed and not self.running else None),
                "last_source_status": self.last_source_status,
                "last_checked_at": self.last_checked_at}

    def status(self):
        with self.condition:
            return self._status_locked()

    def read_snapshot(self, *, events_path=None, stale_after=600):
        # Read under the status lock so a completed failure cannot be hidden
        # by an older successful archive. Unchanged source timestamps and rows
        # are historical, not evidence of a newer successful fetch.
        with self.condition:
            data = read_news(self.feed_path, events_path=events_path, stale_after=stale_after,
                             now=self.wall_clock())
            if self.last_poll_failed_at is None:
                return data
            data.update(state="stale" if data["items"] else "error",
                        source_status="error", last_poll_failed_at=self.last_poll_failed_at)
            data["sources"] = [{**row, "status": "stale"} for row in data["sources"]]
            data["event_context"] = {"state":"error", "generated_at":None, "items":{},
                                     "symbol":None, "venue":None}
            return data

    def set_enabled(self, enabled):
        if type(enabled) is not bool:
            raise ValueError("enabled must be boolean")
        with self.condition:
            if self.closed:
                raise ValueError("news worker closed")
            if self.enabled != enabled:
                self.epoch += 1
                self.enabled = enabled
                self.condition.notify_all()
            return self._status_locked()

    def _admit(self, epoch):
        with self.condition:
            return not self.closed and self.enabled and self.epoch == epoch

    def step(self):
        """Run at most one due cycle; direct invocation is useful for tests."""
        with self.condition:
            if self.closed or not self.enabled or self.running or self.clock() < self.deadline:
                return False
            self.running = True
            epoch = self.epoch
        state, stamp = "error", self.wall_clock().isoformat()
        failed = stamp
        try:
            # Persist an incomplete-attempt marker *before* admitting network
            # requests. A process crash or failed publication keeps it; only
            # successful collector completion clears it.
            _atomic(self.attempt_path, {"at": stamp})
            result = self.collector(self.db_path, self.feed_path, may_fetch=lambda: self._admit(epoch))
            state = result["source_status"]
            stamp = result["generated_at"]
            self.attempt_path.unlink(missing_ok=True)
            failed = None
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
            # Do not invent headlines, leak paths, or retry in a tight loop.
            state, stamp = "error", self.wall_clock().isoformat()
            failed = stamp
            try:
                _atomic(self.attempt_path, {"at": stamp})
            except (OSError, ValueError):
                # The previous durable marker, if writable at admission,
                # already records that the attempt did not complete.
                pass
        finally:
            if failed is not None:
                state, stamp = "error", failed
            with self.condition:
                self.running = False
                self.deadline = self.clock() + self.interval
                self.last_source_status, self.last_checked_at = state, stamp
                self.last_poll_failed_at = failed
                if self.closed:
                    self._release_locked()
                self.condition.notify_all()
        return True

    def _loop(self):
        while True:
            with self.condition:
                if self.closed:
                    return
                if not self.enabled or self.running:
                    self.condition.wait()
                    continue
                delay = self.deadline-self.clock()
                if delay > 0:
                    self.condition.wait(timeout=delay)
                    continue
            self.step()

    def start(self):
        with self.condition:
            if self.closed or self.thread is not None:
                raise ValueError("news worker cannot be started again")
            self.thread = Thread(target=self._loop, daemon=True, name="paper-news")
            self.thread.start()

    def close(self):
        with self.condition:
            self.closed, self.enabled = True, False
            self.epoch += 1
            if not self.running:
                self._release_locked()
            self.condition.notify_all()
        if self.thread is not None:
            self.thread.join(timeout=1)
