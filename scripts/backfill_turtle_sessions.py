#!/usr/bin/env python3
"""backfill_turtle_sessions.py — build/maintain session_bars (17:00 NY days).

Session = 17:00 America/New_York -> next 17:00 NY (DST-correct via zoneinfo,
weekend sessions kept — crypto doesn't sleep, CEO 2026-12-21).

Sources (both local, house rule):
  - data/klines_multiyear.db  klines_1h_multiyear SOLUSDT (9y, deep history)
  - data/candles.db           candles_1h SOL (live, current)
Overlapping period prefers candles_1h (the live house feed).

Usage:
  python3 backfill_turtle_sessions.py             # full rebuild for SOL
  python3 backfill_turtle_sessions.py --token SOL
  python3 backfill_turtle_sessions.py --incremental   # only sessions completed
                                                      # since last stored one
"""
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import CANDLES_DB

NY = ZoneInfo('America/New_York')
KLINES_DB = os.path.join(os.path.dirname(CANDLES_DB), 'klines_multiyear.db')


# ── session calendar (17:00 NY wall clock, fixed through DST) ──────────────
def session_start_epoch(bar_ts: int) -> int:
    """Epoch of the 17:00 NY session boundary that owns bar_ts."""
    local = datetime.fromtimestamp(bar_ts, NY)
    boundary_date = local.date() if (local.hour, local.minute) >= (17, 0) \
        else local.date() - timedelta(days=1)
    return int(datetime(boundary_date.year, boundary_date.month, boundary_date.day,
                        17, 0, tzinfo=NY).timestamp())


def session_end_epoch(session_start: int) -> int:
    """Epoch when this session completes (next local date 17:00 NY)."""
    local = datetime.fromtimestamp(session_start, NY)
    nxt = local.date() + timedelta(days=1)
    return int(datetime(nxt.year, nxt.month, nxt.day, 17, 0,
                        tzinfo=NY).timestamp())


def is_session_complete(session_start: int, now: int = None) -> bool:
    return (now or int(datetime.now(timezone.utc).timestamp())) \
        >= session_end_epoch(session_start)


# ── data loading ───────────────────────────────────────────────────────────
def load_hourly(token: str):
    """Merged 1h bars [(ts, o, h, l, c, v)] chronological, candles_1h wins
    on duplicate timestamps. Empty list on any source failure."""
    bars = {}
    # deep history (BTC/ETH/SOL/DOGE only — absent for other tokens)
    sym = token.upper() + 'USDT'
    try:
        db = sqlite3.connect(f'file:{KLINES_DB}?mode=ro', uri=True)
        for ts, o, h, l, c in db.execute(
                'SELECT ts, open, high, low, close FROM klines_1h_multiyear '
                'WHERE symbol = ?', (sym,)):
            bars[int(ts)] = (float(o), float(h), float(l), float(c), 0.0)
        db.close()
    except Exception as e:
        print(f'  [klines] {sym}: {e}')
    # live house feed wins on overlap
    try:
        db = sqlite3.connect(f'file:{CANDLES_DB}?mode=ro', uri=True)
        for ts, o, h, l, c, v in db.execute(
                'SELECT ts, open, high, low, close, volume FROM candles_1h '
                'WHERE token = ?', (token.upper(),)):
            bars[int(ts)] = (float(o), float(h), float(l), float(c), float(v))
        db.close()
    except Exception as e:
        print(f'  [candles_1h] {token}: {e}')
    return sorted(bars.items())


def aggregate_sessions(hourly, complete_only=True):
    """Group 1h bars into session dicts. complete_only drops the in-progress
    session (never feed a partial day to the bands — Pine rule)."""
    sessions = {}
    order = []
    for ts, (o, h, l, c, v) in hourly:
        ss = session_start_epoch(ts)
        if ss not in sessions:
            sessions[ss] = {'session_start': ss, 'open': o, 'high': h,
                            'low': l, 'close': c, 'volume': v, 'bars': 1}
            order.append(ss)
        else:
            s = sessions[ss]
            s['high'] = max(s['high'], h)
            s['low'] = min(s['low'], l)
            s['close'] = c
            s['volume'] += v
            s['bars'] += 1
    out = [sessions[ss] for ss in sorted(order)]
    if complete_only:
        out = [s for s in out if is_session_complete(s['session_start'])]
    return out


# ── storage ────────────────────────────────────────────────────────────────
DDL = ('CREATE TABLE IF NOT EXISTS session_bars ('
       'token TEXT NOT NULL, session_start INTEGER NOT NULL, '
       '"open" REAL, high REAL, low REAL, close REAL, volume REAL, '
       'bars INTEGER, PRIMARY KEY (token, session_start))')


def write_sessions(token: str, sessions, conn=None):
    own = conn is None
    if own:
        conn = sqlite3.connect(CANDLES_DB, timeout=30)
    try:
        conn.execute(DDL)
        conn.executemany(
            'INSERT OR REPLACE INTO session_bars VALUES (?,?,?,?,?,?,?,?)',
            [(token.upper(), s['session_start'], s['open'], s['high'],
              s['low'], s['close'], s['volume'], s['bars'])
             for s in sessions])
        conn.commit()
    finally:
        if own:
            conn.close()


def read_sessions(token: str):
    """Completed sessions for token, chronological [(session_start,o,h,l,c)]."""
    db = sqlite3.connect(f'file:{CANDLES_DB}?mode=ro', uri=True)
    try:
        return [(r[0], r[1], r[2], r[3], r[4]) for r in db.execute(
            'SELECT session_start, "open", high, low, close FROM session_bars '
            'WHERE token = ? ORDER BY session_start', (token.upper(),))]
    finally:
        db.close()


def incremental(token: str, bar_ts: int):
    """Aggregate only the sessions that contain bars at/after bar_ts — the
    cheap per-run maintenance path used by turtle_trader on rollover."""
    hourly = [b for b in load_hourly(token) if b[0] >= bar_ts]
    return aggregate_sessions(hourly, complete_only=True)


def main():
    token = 'SOL'
    args = sys.argv[1:]
    if '--token' in args:
        token = args[args.index('--token') + 1]
    hourly = load_hourly(token)
    if not hourly:
        print(f'no hourly data for {token}')
        sys.exit(1)
    sessions = aggregate_sessions(hourly, complete_only=True)
    write_sessions(token, sessions)
    # gap report: sessions missing bars (24h of1h bars, ±1 for DST hour)
    thin = [s for s in sessions if s['bars'] < 23]
    first = datetime.fromtimestamp(sessions[0]['session_start'], timezone.utc)
    last = datetime.fromtimestamp(sessions[-1]['session_start'], timezone.utc)
    print(f'{token}: {len(sessions)} completed sessions  '
          f'{first:%Y-%m-%d} -> {last:%Y-%m-%d}  '
          f'({len(hourly)} hourly bars in, {len(thin)} thin sessions)')
    if thin:
        print('  thin (<23 bars):',
              [datetime.fromtimestamp(s['session_start'], timezone.utc).strftime('%Y-%m-%d')
               for s in thin[:10]], '...' if len(thin) > 10 else '')


if __name__ == '__main__':
    main()
