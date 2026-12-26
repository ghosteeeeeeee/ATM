#!/usr/bin/env python3
"""Disposition reads due 2026-12-26 (brain_auditor #433):

1. amplify-grind-breakout-short-midband-walk — 1m candle walk of the
   short-rsi-floor-knife blocked grind_breakout_short first-fires
   (signals_hermes_runtime.db), live-exit-engine proxy, pnl_usdt units.
2. amplify-continuation-high-long-early — gate_shadow token-day-dedup
   clone-hunt read (same unit as #429 bbsqueeze read).
3. be-arm-peak-structural-read (bar recompute — printed for the registry write).
4. pc-short-giveback-watch 60d n.

Read-only. Usage: python3 analysis/amplify_walks_2026-12-26.py [--selfcheck]
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, '/root/.hermes/scripts')
from paths import *  # noqa

import psycopg2

AMOUNT = 11.10          # live floor + all 4 historical grind SHORT trades
MAX_HOLD_MIN = 240      # flat exit at 4h if no stop/target/trail
ARM_PCT = 0.004         # PM_TRAIL_ACTIVATE_PCT
TRAIL_PCT = 0.002       # PM_TRAIL_DISTANCE_PCT
HML_LEV = 5.0           # CUT_LOSER_PNL -4% acct / lev5 -> 0.8% price
CUT_LOSER_PNL = -4.00

SIGNALS_DB = os.path.join(HERMES_DATA, 'signals_hermes_runtime.db')
CANDLES_DB = os.path.join(HERMES_DATA, 'candles.db')
GATE_DB = '/root/.hermes/brain/gate_shadow.db'


def _to_ts(s):
    if isinstance(s, datetime):
        dt = s
    else:
        dt = datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def load_blocked():
    c = sqlite3.connect(f'file:{SIGNALS_DB}?mode=ro', uri=True)
    try:
        rows = c.execute("""
            SELECT id, token, price, rsi_14, created_at FROM signals
            WHERE signal_type='grind_breakout_short'
              AND decision_reason LIKE '%short-rsi-floor-knife%'
              AND created_at >= datetime('now','-30 days')
            ORDER BY created_at
        """).fetchall()
    finally:
        c.close()
    return rows


def load_candles(token, t0, t1):
    db = sqlite3.connect(f'file:{CANDLES_DB}?mode=ro', uri=True)
    try:
        rows = db.execute(
            "SELECT ts, high, low, close FROM candles_1m "
            "WHERE token=? AND ts>=? AND ts<? ORDER BY ts",
            (token, int(t0), int(t1)),
        ).fetchall()
    finally:
        db.close()
    return rows


def atr14_pct(pre_rows, entry):
    """Mean true range over up to 14 pre-signal 1m bars, as PERCENT of entry."""
    if len(pre_rows) < 3 or not entry:
        return None
    trs = []
    prev_close = None
    for _ts, h, l, cl in pre_rows[-14:]:
        h, l, cl = float(h), float(l), float(cl)
        if prev_close is None:
            tr = h - l
        else:
            tr = max(h - l, abs(h - prev_close), abs(l - prev_close))
        trs.append(tr)
        prev_close = cl
    if not trs:
        return None
    return (sum(trs) / len(trs)) / entry * 100.0


def eff_sl_tp(atr_pct):
    """Return (sl_frac, tp_frac) using the live corrected norm math."""
    if atr_pct is None:
        return 0.015, 0.015  # SL_PCT_FALLBACK / ATR_TP_MIN
    sys.path.insert(0, '/root/.hermes/scripts')
    from tpsl_utils import compute_atr_sl_pct_norm, compute_atr_tp_pct_norm
    return (compute_atr_sl_pct_norm(atr_pct),
            compute_atr_tp_pct_norm(atr_pct))


def walk_one(token, entry, ts0):
    """Replay 1m candles SHORT from entry. Returns dict or None (no candles)."""
    pre = load_candles(token, ts0 - 7200, ts0)
    post = load_candles(token, ts0, ts0 + MAX_HOLD_MIN * 60 + 120)
    post = [r for r in post if r[0] >= ts0]
    if not post or not pre:
        return None
    atr_pct = atr14_pct(pre, entry)
    sl, tp = eff_sl_tp(atr_pct)
    hml = max(0.5 * ((atr_pct or 0) / 100.0), abs(CUT_LOSER_PNL) / HML_LEV / 100.0)

    armed = False
    peak_fav = 0.0
    exit_reason = 'time_exit'
    exit_px = entry
    for i, (ts, h, l, cl) in enumerate(post):
        if (ts - ts0) / 60.0 >= MAX_HOLD_MIN:
            break
        h, l, cl = float(h), float(l), float(cl)
        adv = (h - entry) / entry          # adverse for SHORT = up
        fav = (entry - l) / entry          # favorable = down
        # adverse first — conservative ordering within a candle
        if adv >= hml:
            exit_reason, exit_px = 'hard_max_loss', entry * (1 + hml)
            break
        if adv >= sl:
            exit_reason, exit_px = 'atr_sl_hit', entry * (1 + sl)
            break
        if fav >= tp:
            exit_reason, exit_px = 'tp_hit', entry * (1 - tp)
            break
        peak_fav = max(peak_fav, fav)
        if not armed and peak_fav >= ARM_PCT:
            armed = True
        if armed and fav > 0 and (peak_fav - fav) >= TRAIL_PCT:
            exit_reason, exit_px = 'profit-monster-trail', entry * (1 - (peak_fav - TRAIL_PCT))
            break
        if i == len(post) - 1 or (ts - ts0) / 60.0 >= MAX_HOLD_MIN - 1:
            exit_reason, exit_px = 'time_exit', cl
    else:
        exit_reason, exit_px = 'time_exit', float(post[-1][3])

    move = (entry - exit_px) / entry  # SHORT price move (positive = win)
    return dict(exit=exit_reason, move=move, pnl=AMOUNT * move,
                armed=armed, atr_pct=atr_pct, sl=sl, tp=tp)


def grind_walk():
    blocked = load_blocked()
    now = datetime.now(timezone.utc)
    results = []
    for _sid, token, price, _rsi, created in blocked:
        try:
            entry = float(price)
        except (TypeError, ValueError):
            continue
        ts0 = _to_ts(created)
        w = walk_one(token, entry, ts0)
        if w is None:
            results.append(dict(token=token, created=created, nocandle=True))
            continue
        w.update(token=token, created=created, ts0=ts0, entry=entry)
        results.append(w)
    decided = [r for r in results if not r.get('nocandle')]

    # fk: live grind-breakout- SHORT winners whose token|day also in blocked set
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT token, pnl_usdt, DATE(open_time) FROM trades
        WHERE status='closed' AND direction='SHORT' AND pnl_usdt > 0
          AND signal LIKE '%%grind-breakout-%%'
          AND close_time > NOW() - INTERVAL '30 days'
    """)
    live_winners = cur.fetchall()
    cur.execute("""
        SELECT token, pnl_usdt FROM trades
        WHERE status='closed' AND direction='SHORT'
          AND signal LIKE '%%grind-breakout-%%'
          AND close_time > NOW() - INTERVAL '30 days'
    """)
    live_all = cur.fetchall()
    conn.close()

    blocked_days = {(r['token'], str(r['created'])[:10]) for r in decided}
    fk_n = sum(1 for t, _p, d in live_winners if (t, str(d)[:10]) in blocked_days)
    fk_d = sum(float(p) for t, p, d in live_winners if (t, str(d)[:10]) in blocked_days)
    live_win_d = sum(float(p) for _t, p, _d in live_winners) or 0.0

    def win_net(days):
        cut = (now - timedelta(days=days)).timestamp()
        return sum(r['pnl'] for r in decided if r['ts0'] >= cut)

    net30 = sum(r['pnl'] for r in decided)
    n = len(decided)
    fresh14 = sum(1 for r in decided if r['ts0'] >= (now - timedelta(days=14)).timestamp())
    exits = {}
    for r in decided:
        exits[r['exit']] = exits.get(r['exit'], 0) + 1
    wins = sum(1 for r in decided if r['pnl'] > 0)
    nocandle = sum(1 for r in results if r.get('nocandle'))

    bars = {
        'i_n_ge_20': n >= 20,
        'ii_net_ge_1': net30 >= 1.00,
        'iii_same_sign': (win_net(7) > 0, win_net(14) > 0, net30 > 0),
        'iv_fk_lt_20': (fk_n / len(live_winners) * 100 if live_winners else 0.0) < 20
                       and (abs(fk_d) / live_win_d * 100 if live_win_d else 0.0) < 20,
        'vi_fresh14_ge_10': fresh14 >= 10,
    }
    return dict(cohort_raw=len(blocked), n_decided=n, nocandle=nocandle,
                net30=round(net30, 2), wins=wins,
                wr=round(100.0 * wins / n, 1) if n else 0,
                win_7d=round(win_net(7), 2), win_14d=round(win_net(14), 2),
                fresh14=fresh14, exits=exits,
                fk_n=fk_n, live_winners=len(live_winners),
                fk_d=round(fk_d, 2), live_win_d=round(live_win_d, 2),
                live_30d_n=len(live_all), bars=bars,
                all_pass=all([bars['i_n_ge_20'], bars['ii_net_ge_1'],
                              all(bars['iii_same_sign']), bars['iv_fk_lt_20'],
                              bars['vi_fresh14_ge_10']]))


def gate_parent_bars():
    """Bar (v): SHORT-MIDBAND + SHORT-RSI-FLOOR blocked populations (30d)."""
    db = sqlite3.connect(f'file:{GATE_DB}?mode=ro', uri=True)
    out = {}
    for g in ('SHORT-MIDBAND', 'SHORT-RSI-FLOOR'):
        row = db.execute("""
            SELECT COUNT(*), SUM(CASE WHEN would_pnl IS NOT NULL THEN 1 ELSE 0 END),
                   COALESCE(SUM(would_pnl),0), COALESCE(SUM(would_win),0)
            FROM events WHERE gate=? AND blocked_at >= datetime('now','-30 days')
        """, (g,)).fetchone()
        out[g] = dict(raw=row[0], decided=row[1] or 0,
                      net=round(row[2], 2), wins=row[3] or 0)
    db.close()
    return out


def cont_read():
    """Bar read for amplify-continuation-high-long-early (token-day dedup, #429 unit)."""
    db = sqlite3.connect(f'file:{GATE_DB}?mode=ro', uri=True)
    windows = {}
    for w in (7, 14, 30):
        raw = db.execute("""
            SELECT COUNT(*), COALESCE(SUM(would_pnl),0)
            FROM events WHERE outcome_signal LIKE 'continuation%' AND direction='LONG'
              AND would_pnl IS NOT NULL AND blocked_at >= datetime('now', ?)
        """, (f'-{w} days',)).fetchone()
        ded = db.execute("""
            SELECT COUNT(*), COALESCE(SUM(p),0) FROM (
              SELECT token, substr(blocked_at,1,10) d, MAX(would_pnl) p
              FROM events WHERE outcome_signal LIKE 'continuation%' AND direction='LONG'
                AND would_pnl IS NOT NULL AND blocked_at >= datetime('now', ?)
              GROUP BY token, d)
        """, (f'-{w} days',)).fetchone()
        windows[f'{w}d'] = dict(raw_n=raw[0], raw_net=round(raw[1], 2),
                                dedup_n=ded[0], dedup_net=round(ded[1], 2))
    db.close()
    w30 = windows['30d']
    bars = {
        'i_dedup_n_ge_15': w30['dedup_n'] >= 15,
        'ii_net_ge_1': w30['dedup_net'] >= 1.00,
        'iii_same_sign': (windows['7d']['dedup_net'] > 0,
                          windows['14d']['dedup_net'] > 0,
                          w30['dedup_net'] > 0),
    }
    return dict(windows=windows, bars=bars,
                all_pass=all(bars.values()))


def be_arm_peak():
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*), SUM(CASE WHEN pnl_usdt>0 THEN 1 ELSE 0 END),
               COALESCE(SUM(pnl_usdt),0),
               COALESCE(SUM(CASE WHEN pnl_usdt<0 AND mae_pct>0.10 THEN -pnl_usdt ELSE 0 END),0),
               COALESCE(SUM(CASE WHEN pnl_usdt>0 AND mae_pct>0.10 THEN pnl_usdt ELSE 0 END),0),
               COALESCE(SUM(CASE WHEN pnl_usdt>0 AND mae_pct>0.10 THEN 1 ELSE 0 END),0)
        FROM trades WHERE status='closed' AND signal LIKE 'ai-trader%%'
          AND open_time > TIMESTAMP '2026-11-22 23:45:00'
          AND mfe_pct >= 0.40 AND mfe_pct < 2.5
    """)
    n, wins, net, save, cost, nfk = cur.fetchone()
    conn.close()
    cf = float(save) - float(cost)
    bars = {
        'i_n_ge_20': n >= 20,
        'ii_cf_ge_1_50': cf >= 1.50,
        'iv_fk_lt_20': (float(nfk) / wins * 100 if wins else 100.0) < 20,
    }
    return dict(n=n, wins=wins, net=round(float(net), 2),
                cf_save=round(float(save), 2), cf_cost=round(float(cost), 2),
                cf_net=round(cf, 2), nfk=nfk,
                fk_pct=round(100.0 * nfk / wins, 1) if wins else None,
                bars=bars, revert_triggered=all(bars.values()))


def pc_short_60d():
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*), COALESCE(SUM(pnl_usdt),0) FROM trades
        WHERE status='closed' AND direction='SHORT'
          AND signal LIKE 'pump-chain%%'
          AND close_time > NOW() - INTERVAL '60 days'
    """)
    n, net = cur.fetchone()
    conn.close()
    return dict(n=n, net=round(float(net), 2), bar_i=n >= 15)


def selfcheck():
    # atr tier sanity: 2% ATR -> HIGH tier k; sl clamped to [0.015, 0.025]
    sl, tp = eff_sl_tp(2.0)
    assert 0.015 <= sl <= 0.025, sl
    assert 0.015 <= tp <= 0.020, tp
    sl0, tp0 = eff_sl_tp(None)
    assert sl0 == 0.015 and tp0 == 0.015
    # SHORT walk arithmetic: entry 1.0, exit at +1% adverse -> pnl = -1% * 11.10
    entry, exit_px = 1.0, 1.01
    move = (entry - exit_px) / entry
    assert round(AMOUNT * move, 4) == -0.111
    # token-day dedup count sanity on gate db
    db = sqlite3.connect(f'file:{GATE_DB}?mode=ro', uri=True)
    n = db.execute("""SELECT COUNT(*) FROM (
        SELECT token, substr(blocked_at,1,10) FROM events
        WHERE outcome_signal LIKE 'continuation%' AND direction='LONG'
          AND would_pnl IS NOT NULL AND blocked_at >= datetime('now','-30 days')
        GROUP BY token, substr(blocked_at,1,10))""").fetchone()[0]
    db.close()
    assert n == 8, n
    print('selfcheck PASS')


if __name__ == '__main__':
    if '--selfcheck' in sys.argv:
        selfcheck()
        sys.exit(0)

    print('=== be-arm-peak-structural-read ===')
    print(json.dumps(be_arm_peak(), indent=1))
    print('\n=== pc-short-giveback-watch ===')
    print(json.dumps(pc_short_60d(), indent=1))
    print('\n=== grind-breakout-short knife walk ===')
    print(json.dumps(grind_walk(), indent=1))
    print('\n=== bar (v) parent gates 30d ===')
    print(json.dumps(gate_parent_bars(), indent=1))
    print('\n=== continuation-high-long-early clone-hunt ===')
    print(json.dumps(cont_read(), indent=1))
