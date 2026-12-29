"""Read-only, loopback futures paper ledger view; no exchange/network client."""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

import json
from math import fsum
from pathlib import Path
import socket
import sqlite3

from .dashboard import _loopback, _policy
from .data import INTERVALS
from .futures_data import _symbol
from .futures_paper import _status
from .models import finite_number
from .paper import _tx
from .brand_art import load_brand_art
from .research_catalog import CATALOG_PATH, research_payload

_MAX_FILLS = 100
_MAX_POINTS = 800
_PRICE_BARS = 120
_KNOWN_STRATEGIES = {"cash", "trend", "always-long", "always-short"}


def _number(label, value):
    return finite_number(label, value)


def _stamp(value):
    stamp = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
        raise ValueError("invalid ledger timestamp")
    return stamp.astimezone(timezone.utc)


def _direction(value):
    if type(value) is not int or value not in (-1, 0, 1):
        raise ValueError("invalid ledger direction")
    return value


def _strategy(raw):
    # The ledger permits custom strategy identifiers. Never send arbitrary
    # identifiers (which could contain local paths or private values) to a UI.
    if isinstance(raw, str) and len(raw) <= 512:
        try:
            obj = json.loads(raw)
        except (ValueError, RecursionError):
            obj = None
        if isinstance(obj, dict) and isinstance(obj.get("strategy"), str) and obj["strategy"] in _KNOWN_STRATEGIES:
            out = {"name": obj["strategy"]}
            if type(obj.get("version")) is int and 1 <= obj["version"] <= 1_000:
                out["version"] = obj["version"]
            for key in ("fast", "slow"):
                if type(obj.get(key)) is int and 1 <= obj[key] <= 10_000:
                    out[key] = obj[key]
            return out
    return {"name": "custom"}


def _sample_curve(curve):
    """Keep endpoints and local extrema with real timestamps, bound UI payload."""
    n = len(curve)
    if n <= _MAX_POINTS:
        selected = range(n)
    else:
        # Two extrema per bucket, with endpoint ordering retained.
        buckets = (_MAX_POINTS - 2) // 2
        indices = {0, n-1}
        for i in range(buckets):
            lo = 1 + i * (n-2) // buckets
            hi = 1 + (i+1) * (n-2) // buckets
            span = range(lo, hi)
            if span:
                indices.add(min(span, key=lambda j: curve[j]["equity"]))
                indices.add(max(span, key=lambda j: curve[j]["equity"]))
        selected = sorted(indices)
    return [{"timestamp": _stamp(curve[i]["timestamp"]).isoformat(),
             "equity": _number("equity", curve[i]["equity"])} for i in selected]


def _fill(row):
    action, reason = row["action"], row["reason"]
    if action not in ("open", "close"):
        raise ValueError("invalid ledger fill")
    return {"timestamp": _stamp(row["timestamp"]).isoformat(), "action": action,
            "direction": _direction(row["direction"]), "quantity": _number("quantity", row["quantity"]),
            "price": _number("price", row["price"]), "fee": _number("fee", row["fee"]),
            "net_pnl": None if row["net_pnl"] is None else _number("net_pnl", row["net_pnl"]),
            "reason": reason if reason in ("signal", "liquidation", "drawdown", "terminal") else "other"}


def _intent(row):
    if row is None:
        return None
    return {"direction": _direction(row["direction"]),
            "eligible_open": _stamp(row["eligible_open"]).isoformat(),
            "reason": row["reason"] if row["reason"] in ("signal", "manual-halt") else "other"}


def _snapshot(state, mark, now):
    venue = state["data_source"]
    interval = state["interval"]
    if state["mode"] != "futures-paper-watch" or venue not in ("binance-usdm", "synthetic", "custom"):
        raise ValueError("expected futures paper ledger")
    if interval not in INTERVALS or interval == "1s":
        raise ValueError("invalid ledger interval")
    now = _stamp(now)
    last_open = _stamp(state["last_timestamp"])
    last_close = last_open + timedelta(seconds=INTERVALS[interval])
    observed = _stamp(state["last_observation"])
    candle_age = (now-last_close).total_seconds()
    observation_age = (now-observed).total_seconds()
    threshold = max(120, 2*INTERVALS[interval])
    clock_anomaly = candle_age < 0 or observation_age < 0 or observed < last_close
    stale = clock_anomaly or candle_age > threshold or observation_age > threshold
    start = _number("initial cash", state["initial_cash"])
    equity = _number("final equity", state["final_equity"])
    net = _number("net pnl", equity-start)
    trades = state["trades"]
    closed = _number("closed net pnl", fsum(_number("closed pnl", f["net_pnl"]) for f in trades
                                            if f["action"] == "close"))
    direction = _direction(state["open_direction"])
    mark = _number("mark close", mark)
    if mark <= 0:
        raise ValueError("invalid mark price")
    quantity, entry = 0.0, None
    if direction:
        last = _fill(trades[-1])
        if last["action"] != "open" or last["direction"] != direction or last["quantity"] <= 0:
            raise ValueError("open position and fill history disagree")
        quantity, entry = last["quantity"], last["price"]
    win_rate = None if state["win_rate"] is None else _number("win rate", state["win_rate"])
    return {
        "schema": "tradebot.futures-paper-dashboard.v1", "money": "simulated", "exchange_orders": False,
        "data_source": venue, "symbol": _symbol(state["symbol"]), "interval": interval,
        "strategy": _strategy(state["strategy"]), "snapshot_at": now.isoformat(),
        "activation_at": _stamp(state["activation_time"]).isoformat(),
        "last_bar_open": last_open.isoformat(), "last_bar_close": last_close.isoformat(),
        "last_observation": observed.isoformat(), "bar_age_seconds": max(0, int(candle_age)),
        "observation_age_seconds": max(0, int(observation_age)), "stale_after_seconds": threshold,
        "freshness": "clock-anomaly" if clock_anomaly else "stale" if stale else "recent",
        "risk_halted": bool(state["risk_halted"]), "manual_halted": bool(state["manual_halted"]),
        "halt_reason": state["halt_reason"] if state["halt_reason"] in ("manual", "drawdown", "liquidation") else None,
        "initial_cash": start, "equity": equity, "net_pnl": net,
        "closed_net_pnl": closed, "open_net_contribution": _number("open net contribution", net-closed) if direction else 0.0,
        "total_return": _number("total return", state["total_return"]),
        "max_drawdown": _number("max drawdown", state["max_drawdown"]),
        "fees_paid": _number("fees paid", state["fees_paid"]), "funding_net": _number("funding net", state["funding_net"]),
        "win_rate": win_rate, "closed_trades": int(state["closed_trades"]), "trade_count": len(trades),
        "liquidations": int(state["liquidations"]), "funding_events": int(state["funding_events"]),
        "position": {"direction": direction, "quantity": quantity, "entry_price": entry, "mark_price": mark,
                     "mark_notional": _number("mark notional", quantity * mark),
                     "leverage": _number("configured leverage", state["config"]["leverage"])},
        "next_intent": _intent(state["next_intent"]), "pending_count": len(state["pending_intents"]),
        "total_bars": int(state["total_bars"]), "equity_curve": _sample_curve(state["equity_curve"]),
        "fills": [_fill(f) for f in reversed(trades[-_MAX_FILLS:])], "fill_limit": _MAX_FILLS,
    }


def _price_curve(conn):
    """Bounded, chronological closing mark observations; never extrapolate ticks."""
    rows = conn.execute(
        "SELECT stamp,mark FROM futures_bars ORDER BY stamp DESC LIMIT ?", (_PRICE_BARS,)
    )
    curve = []
    for row in rows:
        mark = json.loads(row["mark"])
        if not isinstance(mark, list) or len(mark) != 5:
            raise ValueError("invalid stored mark")
        opened, high, low, close = (_number("mark OHLC", value) for value in mark[:4])
        if not (0 < low <= min(opened, close) <= max(opened, close) <= high):
            raise ValueError("invalid mark OHLC")
        curve.append({"timestamp": _stamp(row["stamp"]).isoformat(), "price": close,
                      "open": opened, "high": high, "low": low})
    return curve[::-1]


def read_futures_snapshot(db_path, *, now=None):
    """Read one committed SQLite snapshot, without altering or creating a ledger.

    Last mark and account report are read under the same transaction. The view
    exposes only an explicit whitelist, omitting raw strategy IDs and paths.
    """
    path = Path(db_path).resolve(strict=True)
    if not path.is_file():
        raise ValueError("expected the existing futures paper database file")
    # Do not use immutable=1: a concurrently updating ledger is supported.
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=2, isolation_level=None)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        with _tx(conn, write=False):
            state = _status(conn)
            prices = _price_curve(conn)
            if not prices or _stamp(prices[-1]["timestamp"]) != _stamp(state["last_timestamp"]):
                raise ValueError("futures ledger has no consistent final mark")
            snapshot = _snapshot(state, prices[-1]["price"], now if now is not None else datetime.now(timezone.utc))
            return {**snapshot, "price_curve": prices}


def create_futures_server(db_path, *, host="127.0.0.1", port=0):
    """One explicitly chosen local ledger; no URL-level DB selector or mutations."""
    host = _loopback(host)
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("port must be an integer between 0 and 65535")
    path = Path(db_path).resolve(strict=True)
    read_futures_snapshot(path)  # Fail early for a missing/non-futures ledger.
    document = files("tradebot").joinpath("resources", "futures_dashboard.html").read_bytes()
    document = document.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    policy = _policy(document)
    art = load_brand_art()

    class Handler(BaseHTTPRequestHandler):
        server_version = "PaperLab"
        sys_version = ""

        def log_message(self, *_args):
            pass

        def _write(self, status, mime, data):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Security-Policy", policy)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def do_GET(self):
            port_num = self.server.server_address[1]
            bound = f"[{host}]" if ":" in host else host
            allowed = {f"{bound}:{port_num}", f"localhost:{port_num}"}
            if port_num == 80:
                allowed.update((bound, "localhost"))
            if len(self.headers.get_all("Host", [])) != 1 or self.headers.get("Host", "").lower() not in allowed:
                return self._write(403, "text/plain; charset=utf-8", b"Local access only.")
            if self.path == "/":
                return self._write(200, "text/html; charset=utf-8", document)
            if self.path in art:
                data, mime = art[self.path]
                return self._write(200, mime, data)
            if self.path == CATALOG_PATH or self.path.startswith(CATALOG_PATH + "/"):
                try:
                    research = research_payload(self.path)
                    if research is not None:
                        payload = json.dumps(research, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
                        return self._write(200, "application/json; charset=utf-8", payload)
                except ValueError:
                    return self._write(503, "application/json", b'{"error":"research archive unavailable"}')
            if self.path != "/api/result":
                return self._write(404, "text/plain; charset=utf-8", b"Not found.")
            try:
                result = read_futures_snapshot(path)
                payload = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
            except Exception:
                # Do not reveal local paths, SQLite data, or arbitrary identifiers.
                return self._write(503, "application/json", b'{"error":"snapshot unavailable"}')
            return self._write(200, "application/json; charset=utf-8", payload)

        do_HEAD = do_GET

        def do_POST(self):
            return self._write(405, "text/plain; charset=utf-8", b"Read-only view.")

        do_PUT = do_PATCH = do_DELETE = do_POST

    class Server(ThreadingHTTPServer):
        address_family = socket.AF_INET6 if ":" in host else socket.AF_INET
        daemon_threads = True

    return Server((host, port), Handler)


def serve_futures_dashboard(db_path, *, host="127.0.0.1", port=8765):
    with create_futures_server(db_path, host=host, port=port) as server:
        address, actual_port = server.server_address[:2]
        literal = f"[{address}]" if ":" in address else address
        print(f"Read-only futures PAPER dashboard: http://{literal}:{actual_port}/ (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
