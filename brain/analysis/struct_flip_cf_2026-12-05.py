#!/usr/bin/env python3
"""STRUCT-FLIP early-exit counterfactual (amplify-structure-flip-early-exit, due 2026-12-05).

The live probe (position_manager._struct_flip_shadow, wired 2026-11-21, log-only)
emits `[STRUCT-FLIP-SHADOW] #id ... armed=N` when BTC ema300_position flips against
an open trade's direction MID-HOLD. This script answers the disposition bar:

    SHIP only if 14d 1m-candle walk on never-armed flips:
      n>=30 decided AND net delta >= +$2.00 pnl_usdt AND fk<20%
      (fk = eventual winners whose path crossed the flip before arming)
      AND armed trades untouched (CF applies to armed=0 lines only).

Method:
  cohort   = distinct trade ids in the flip log (archives + live log, earliest line wins)
  decided  = closed PG trades whose flip line had armed=0 (never armed AT the flip)
  cf exit  = 1m close of the trade's token at the flip-detection minute
  delta    = cf_pnl - realized_pnl, both in pnl_usdt = price_move% x amount_usdt / 100
             (UNITS GUARD #193 — never leveraged pnl_pct)
  fk       = realized WINNERS inside the decided cohort (CF would have cut them early)

Usage:
    python3 brain/analysis/struct_flip_cf_2026-12-05.py [--selfcheck]
"""
import glob
import gzip
import os
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'scripts'))
from paths import CANDLES_DB  # noqa: E402

LOG_GLOBS = ['/root/.hermes/logs/archive/pipeline.log.*.gz',
             '/root/.hermes/logs/pipeline.log']
EV_RE = re.compile(
    r'(20\d\d-\d\d-\d\d \d{2}:\d{2}:\d{2}).*STRUCT-FLIP-SHADOW\] #(\d+) '
    r'(\S+) (\S+) BTC ema300=(\w+) \(cross (\d+) after open\) mfe=([-\d.]+) '
    r'armed=(\d) pnl_pct=([-\d.]+) signal=(\S+)')
MIN_N = 30
MIN_DELTA = 2.00
FK_MAX = 20.0
# never-armed-at-flip = mfe below the trail activation (0.40%, PM_TRAIL_ACTIVATE_PCT)
ARM_AT_FLIP_PCT = 0.40


def collect(log_globs=None):
    """-> {trade_id: (log_epoch, token, direction, ema300, cross_epoch, mfe, armed, signal)."""
    out = {}
    for pat in (LOG_GLOBS if log_globs is None else log_globs):
        for f in sorted(glob.glob(pat)):
            opener = gzip.open if f.endswith('.gz') else open
            try:
                fh = opener(f, 'rt', errors='replace')
            except OSError:
                continue
            with fh:
                for line in fh:
                    m = EV_RE.search(line)
                    if not m:
                        continue
                    ts, tid = m.group(1), int(m.group(2))
                    ep = datetime.strptime(ts, '%Y-%m-%d %H:%M:%S').replace(
                        tzinfo=timezone.utc).timestamp()
                    if tid not in out or ep < out[tid][0]:
                        mfe_v = float(m.group(7))
                        # brain_auditor #415: the log's armed= field was units-broken
                        # until then (fraction 0.004 compared to a percent mfe -> ~always
                        # armed=1). Derive it from mfe so pre- and post-fix lines land in
                        # the same cohort instead of splitting on two definitions.
                        armed_v = 1 if mfe_v >= ARM_AT_FLIP_PCT else 0
                        out[tid] = (ep, m.group(3), m.group(4), m.group(5),
                                    int(m.group(6)), mfe_v, armed_v, m.group(9))
    return out


def load_pg(trade_ids):
    if not trade_ids:
        return {}
    con = psycopg2_connect()
    cur = con.cursor()
    out, found = {}, []
    for i in range(0, len(trade_ids), 500):
        chunk = trade_ids[i:i + 500]
        cur.execute(
            """SELECT id, token, direction, entry_price, exit_price, pnl_usdt,
                      amount_usdt, status, trailing_activated, open_time, close_time
               FROM trades WHERE id = ANY(%s)""", (chunk,))
        for r in cur.fetchall():
            out[r[0]] = r
            found.append(r[0])
    con.close()
    return out


def psycopg2_connect():
    import psycopg2
    return psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')


def candle_close(token, epoch):
    con = sqlite3.connect(CANDLES_DB, timeout=5)
    try:
        row = con.execute(
            "SELECT close FROM candles_1m WHERE token=? AND ts<=? "
            "ORDER BY ts DESC LIMIT 1", (token.upper(), int(epoch))).fetchone()
        return row[0] if row else None
    finally:
        con.close()


def pnl_usdt(entry, exit_px, amount, direction):
    entry, exit_px = float(entry), float(exit_px)
    move = (exit_px / entry - 1) * 100
    if str(direction).upper() == 'SHORT':
        move = -move
    return move * float(amount or 0.0) / 100


def run(ev=None, pg=None):
    ev = collect() if ev is None else ev
    pg = load_pg(list(ev)) if pg is None else pg
    decided, armed_lines, still_open, no_candles = [], 0, 0, 0
    for tid, (ep, tok, direc, ema, cross, mfe, armed, sig) in ev.items():
        row = pg.get(tid)
        if row is None:
            no_candles += 1
            continue
        _, _tok, _dir, entry, exit_px, realized, amount, status, trail, ot, ct = row
        entry = float(entry) if entry else None
        realized = float(realized or 0.0)
        amount = float(amount or 0.0)
        if armed == 1:
            armed_lines += 1
            continue
        if status != 'closed' or not exit_px:
            still_open += 1
            continue
        cf_px = candle_close(tok, ep)
        if not cf_px or not entry:
            no_candles += 1
            continue
        cf = pnl_usdt(entry, cf_px, amount, direc)
        decided.append({
            'id': tid, 'token': tok, 'dir': direc, 'signal': sig, 'epoch': ep,
            'realized': realized or 0.0, 'cf': cf,
            'delta': cf - (realized or 0.0),
            'is_win': (realized or 0.0) > 0,
        })
    winners = [d for d in decided if d['is_win']]
    # fk = eventual winners the CF would have turned into non-winners at flip time
    # (cf exit <= 0). Winners that only give back part of the gain are captured by
    # net_delta, not fk — otherwise every winner with a mid-hold flip counts 100%.
    killed = [d for d in winners if d['cf'] <= 0]
    fk_pct = round(100.0 * len(killed) / len(winners), 1) if winners else 0.0
    res = {
        'n_flip_lines': len(ev), 'n_decided': len(decided),
        'armed_at_flip_skipped': armed_lines, 'still_open': still_open,
        'unjoined': no_candles,
        'net_realized': round(sum(d['realized'] for d in decided), 2),
        'net_cf': round(sum(d['cf'] for d in decided), 2),
        'net_delta': round(sum(d['delta'] for d in decided), 2),
        'delta_pos': sum(1 for d in decided if d['delta'] > 0),
        'delta_neg': sum(1 for d in decided if d['delta'] < 0),
        'winners': len(winners), 'fk_killed': len(killed), 'fk_pct': fk_pct,
    }
    return res, decided


def bars(res):
    return {
        'i_n30': res['n_decided'] >= MIN_N,
        'ii_delta_ge_2': res['net_delta'] >= MIN_DELTA,
        'iii_fk_lt_20': res['fk_pct'] < FK_MAX,
    }


def selfcheck():
    # units guard: LONG entry 100 -> 101, amount 11.10 => +0.111
    assert abs(pnl_usdt(100.0, 101.0, 11.10, 'LONG') - 0.111) < 1e-9
    # SHORT gains when price falls
    assert pnl_usdt(100.0, 99.0, 11.10, 'SHORT') > 0
    # log parse on a fabricated line
    line = ('2026-12-05 04:29:34   [STRUCT-FLIP-SHADOW] #17274 BTC SHORT BTC '
            'ema300=ABOVE (cross 1796444880 after open) mfe=0.10 armed=0 '
            'pnl_pct=-0.2 signal=ai-trader-auto — log-only, no exit '
            '(amplify-structure-flip-early-exit)\n')
    m = EV_RE.search(line)
    assert m and int(m.group(2)) == 17274 and m.group(8) == '0', m
    # contra line (before open) must NOT match
    assert not EV_RE.search(line.replace('after open', 'before open'))
    # #415: armed must be derived from mfe, never trusted from the log field —
    # pre-#415 lines carry a units-broken armed=1 on 0.10% peaks.
    with tempfile.NamedTemporaryFile('w', suffix='.log', delete=False) as tf:
        tf.write(line.replace('mfe=0.10 armed=0', 'mfe=0.10 armed=1'))
        tf.write(line.replace('#17274', '#17275').replace('mfe=0.10', 'mfe=0.55'))
        tmp_path = tf.name
    try:
        got = collect([tmp_path])
        assert got[17274][6] == 0, got[17274]  # stale armed=1, mfe 0.10 -> never-armed
        assert got[17275][6] == 1, got[17275]  # mfe 0.55 -> armed
    finally:
        os.unlink(tmp_path)
    print('SELFCHECK PASS')


def main():
    if '--selfcheck' in sys.argv:
        selfcheck()
        return
    res, decided = run()
    b = bars(res)
    print('STRUCT-FLIP early-exit CF (armed=0 cohort only):')
    print(res)
    print('bars:', b)
    print('verdict:', 'SHIP CANDIDATE' if all(b.values()) else
          (f"EXTEND (needs n>=30: {res['n_decided']})" if not b['i_n30'] else 'NO SHIP'))
    worst = sorted(decided, key=lambda d: d['delta'])[:5]
    best = sorted(decided, key=lambda d: -d['delta'])[:5]
    print('worst (CF worse than realized):',
          [(d['id'], d['token'], round(d['delta'], 2)) for d in worst])
    print('best (CF saves):', [(d['id'], d['token'], round(d['delta'], 2)) for d in best])


if __name__ == '__main__':
    main()
