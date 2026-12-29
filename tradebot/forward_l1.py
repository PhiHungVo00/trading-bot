"""One frozen local paper session; injected L1 snapshots only, never venue orders."""
import argparse
import hashlib
import json
import re
import sqlite3
import sys
import time
from contextlib import closing
from decimal import Decimal
from pathlib import Path

D = Decimal
RUN_ID = 'sampled-mid-momentum-v1'
FIELDS = {'venue', 'market', 'symbol', 'provenance', 'size_unit', 'start_ms', 'slots',
          'cadence_ms', 'max_age_ms', 'latency_ms', 'hold_slots',
          'threshold_bps', 'fee_bps', 'slip_bps'}
BOOK = {'venue', 'market', 'symbol', 'provenance', 'size_unit', 'event_ms', 'received_ms',
        'bid', 'ask', 'bid_size', 'ask_size'}
def time_ms():
    return time.time_ns() // 1_000_000


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def integer(n, lo, hi):
    if type(n) is not int or not lo <= n <= hi:
        raise ValueError('integer outside protocol bounds')
    return n


def protocol(plan, now):
    if not isinstance(plan, dict) or set(plan) != FIELDS:
        raise ValueError('invalid plan fields')
    if any(not isinstance(plan[k], str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,48}', plan[k])
           for k in ('venue', 'symbol', 'provenance')):
        raise ValueError('invalid public source or symbol')
    if plan['market'] not in ('spot', 'linear-perpetual') or plan['size_unit'] not in ('base', 'native-unknown'):
        raise ValueError('unknown market/unit')
    # The public depth source has one known perpetual and no verified base size.
    # A matching label from the operator is not an independent quantity attestation.
    instrument = (plan['venue'].lower(), plan['symbol'].upper())
    known = instrument == ('toobit', 'BTC-SWAP-USDT')
    if plan['provenance'].lower() == 'toobit-public-rest' and not known:
        raise ValueError('Toobit public depth source requires its documented instrument')
    if known and (plan['market'], plan['size_unit']) != ('linear-perpetual', 'native-unknown'):
        raise ValueError('Toobit BTC-SWAP-USDT depth is observation-only with unverified units')
    integer(plan['start_ms'], now + 1, 2**53)
    integer(plan['slots'], 3, 10000)
    cadence = integer(plan['cadence_ms'], 1000, 3600000)
    integer(plan['max_age_ms'], 1, cadence)
    integer(plan['latency_ms'], 1, cadence)
    integer(plan['hold_slots'], 1, plan['slots'] - 1)
    for key in ('threshold_bps', 'fee_bps', 'slip_bps'):
        integer(plan[key], 1, 1000)
    return {'strategy': RUN_ID, 'code_sha256': digest(Path(__file__).read_bytes()),
            'registered_ms': now, 'plan': plan, 'initial_cash': '100',
            'allocation_cap': '0.10', 'stress_multiplier': 2}


def new_state():
    return dict(phase='registered', next=0, prev_mid=None, prev_event=None,
                pending=None, position=None, mark=None, cash=['100', '100'],
                wins=[0, 0], roundtrips=0, end_ms=None)


def book_input(book):
    """Pure bridge for an upstream public Book; no fetch, size conversion or sequence."""
    bid, size_b = book.bids[0]
    ask, size_a = book.asks[0]
    return dict(venue=book.venue, market=book.market, symbol=book.symbol,
                provenance=book.provenance,
                size_unit='base' if book.size_unit == 'base' else 'native-unknown',
                event_ms=book.event_ms, received_ms=book.received_ms,
                bid=format(bid, 'f'), ask=format(ask, 'f'),
                bid_size=format(size_b, 'f'), ask_size=format(size_a, 'f'))


def clean_book(book, plan, now, slot):
    if not isinstance(book, dict) or set(book) != BOOK or any(
            book[k] != plan[k] for k in ('venue', 'symbol', 'market', 'provenance', 'size_unit')):
        raise ValueError('wrong book schema or source')
    start = plan['start_ms'] + slot * plan['cadence_ms']
    event = integer(book['event_ms'], start, now)
    received = integer(book['received_ms'], event, now)
    if now - event > plan['max_age_ms']:
        raise ValueError('stale snapshot')
    clean = dict(event_ms=event, received_ms=received)
    for key in ('bid', 'ask', 'bid_size', 'ask_size'):
        value = book[key]
        if not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,13}(?:\.[0-9]{1,12})?', value):
            raise ValueError('expected positive plain decimal string')
        if not D('0.000000000001') <= D(value) <= D('1000000000000'):
            raise ValueError('price or size out of bounds')
        clean[key] = value
    if D(clean['bid']) >= D(clean['ask']):
        raise ValueError('locked or crossed book')
    return clean


def pricing(price, fee, slip, buy):
    sign = 1 if buy else -1
    return [D(price) * (1 + sign * D(slip) * mult / 10000)
            * (1 + sign * D(fee) * mult / 10000) for mult in (1, 2)]


def decide(s, p, i, b, now):
    mid = (D(b['bid']) + D(b['ask'])) / 2
    oldmid, s['prev_mid'] = s['prev_mid'], str(mid)
    s['prev_event'] = b['event_ms']
    if p['market'] != 'spot' or p['size_unit'] != 'base':
        return {'action': 'observe-only', 'reason': 'no-verified-spot-quantity'}
    proceeds = pricing(b['bid'], p['fee_bps'], p['slip_bps'], False)
    pos = s['position']
    if pos is not None:
        qty = D(pos['qty'])
        s['mark'] = dict(slot=i, event_ms=b['event_ms'],
                         equity=[str(D(c) + qty * price) for c, price in zip(s['cash'], proceeds)],
                         enough_size=D(b['bid_size']) >= qty)
        if i < pos['exit_from']:
            return {'action': 'hold'}
        if not s['mark']['enough_size']:
            return {'action': 'hold', 'reason': 'insufficient-bid-size'}
        pnl = [qty * (price - D(cost)) for price, cost in zip(proceeds, pos['cost_per_unit'])]
        s['cash'] = [str(D(c) + qty * price) for c, price in zip(s['cash'], proceeds)]
        s['wins'] = [count + int(x > 0) for x, count in zip(pnl, s['wins'])]
        s['roundtrips'] += 1
        s['position'], s['mark'] = None, None
        return dict(action='close', pnl=[str(x) for x in pnl], qty=str(qty))
    pending, s['pending'] = s['pending'], None
    if pending is not None:
        if b['event_ms'] < pending + p['latency_ms']:
            return {'action': 'abstain', 'reason': 'within-latency'}
        costs = pricing(b['ask'], p['fee_bps'], p['slip_bps'], True)
        qty = min(map(D, s['cash'])) * D('.10') / costs[1]
        if D(b['ask_size']) < qty:
            return {'action': 'abstain', 'reason': 'insufficient-ask-size'}
        s['cash'] = [str(D(c) - qty * price) for c, price in zip(s['cash'], costs)]
        s['position'] = dict(qty=str(qty), exit_from=i+p['hold_slots'],
                             cost_per_unit=list(map(str, costs)))
        s['mark'] = dict(slot=i, event_ms=b['event_ms'],
                         equity=[str(D(c) + qty * price) for c, price in zip(s['cash'], proceeds)],
                         enough_size=D(b['bid_size']) >= qty)
        return dict(action='open', qty=str(qty), effective_cost=list(map(str, costs)))
    if oldmid is not None and mid >= D(oldmid) * (1 + D(p['threshold_bps']) / 10000):
        s['pending'] = now
        return {'action': 'signal-for-next-sample'}
    return {'action': 'abstain', 'reason': 'warmup-or-no-signal'}


def gap(s):
    s['prev_mid'], s['pending'] = None, None


def write_event(db, slot, now, payload):
    db.execute('insert into events values (?, ?, ?)', (slot, now, canonical(payload)))


def cover(db, s, through, now):
    for i in range(s['next'], through):
        write_event(db, i, now, {'action': 'unavailable', 'reason': 'missed-slot'})
        gap(s)
    s['next'] = through


def access(path, action):
    if action == 'register':
        return sqlite3.connect(path, isolation_level=None)
    return sqlite3.connect(Path(path).resolve().as_uri() + ('?mode=ro' if action in ('status', 'history') else '?mode=rw'), uri=True, isolation_level=None)


def session(path, action, data=None, *, clock=time_ms):
    """BEGIN IMMEDIATE serializes accepted slots. Time is injectable for tests only."""
    with closing(access(path, action)) as db:
        db.execute('begin' if action in ('status', 'history') else 'begin immediate')
        now = clock()
        if action == 'register':
            receipt = protocol(data, now)
            db.execute('create table if not exists run(id integer primary key check (id=1),receipt text,state text)')
            db.execute('create table if not exists events(slot integer primary key, recorded_ms integer, decision text)')
            if db.execute('select 1 from run').fetchone():
                raise ValueError('this ledger is already registered')
            s = new_state()
            db.execute('insert into run values(1,?,?)', (canonical(receipt), canonical(s)))
        else:
            row = db.execute('select receipt,state from run where id=1').fetchone()
            if not row:
                raise ValueError('unregistered')
            receipt, s = map(json.loads, row)
            p = receipt['plan']
            if action == 'history':
                return [dict(slot=i, recorded_ms=t, **json.loads(d)) for i,t,d in
                        db.execute('select * from events order by slot')]
            if action == 'start':
                if s['phase'] != 'registered' or now >= p['start_ms'] or now < receipt['registered_ms']:
                    raise ValueError('start once before horizon')
                s['phase'] = 'running'
            elif action in ('observe', 'stop'):
                if s['phase'] != 'running':
                    raise ValueError('run not started or already stopped')
                if digest(Path(__file__).read_bytes()) != receipt['code_sha256']:
                    raise ValueError('engine changed since registration')
                slot = (now - p['start_ms']) // p['cadence_ms']
                if action == 'observe' and slot < s['next']:
                    raise ValueError('early, out of order or consumed slot')
                if action == 'stop' or slot >= p['slots']:
                    cover(db, s, min(p['slots'], max(s['next'], slot)), now)
                    s['phase'] = 'finished' if slot >= p['slots'] else 'stopped-early'
                    s['end_ms'] = now
                    gap(s)
                else:
                    cover(db, s, slot, now)
                    try:
                        b = clean_book(data, p, now, slot)
                    except ValueError as exc:
                        gap(s)
                        out = dict(action='unavailable', reason=str(exc) if data is not None else 'no-source')
                    else:
                        out = {**decide(s, p, slot, b, now), 'book': b}
                    write_event(db, slot, now, out)
                    s['next'] += 1
                    if s['next'] == p['slots']:
                        s['phase'], s['end_ms'] = 'finished', now
                        gap(s)
            elif action != 'status':
                raise ValueError('unsupported action')
            if action != 'status':
                db.execute('update run set state=? where id=1', (canonical(s),))
        db.commit()
        return {'receipt': receipt, 'receipt_sha256': digest(canonical(receipt).encode()),
                'state': s, 'observed_win_rate': [
                    count / s['roundtrips'] if s['roundtrips'] else None for count in s['wins']],
                'automatic_promotion': False, 'venue_orders': 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('register', 'start', 'observe', 'status', 'history', 'stop'))
    parser.add_argument('db', type=Path)
    parser.add_argument('--input', action='store_true', help='read one JSON object from stdin')
    a = parser.parse_args(argv)
    try:
        if a.input:
            if a.action not in ('register', 'observe'):
                raise ValueError('input not accepted for this action')
            raw = sys.stdin.read(16385)
            if len(raw) > 16384:
                raise ValueError('input too large')
            payload = json.loads(raw)
        else:
            payload = None
        print(canonical(session(a.db, a.action, payload)))
    except (ValueError, sqlite3.Error, OSError) as exc:
        parser.exit(2, f'forward-l1: {exc}\n')


if __name__ == '__main__':
    main()
