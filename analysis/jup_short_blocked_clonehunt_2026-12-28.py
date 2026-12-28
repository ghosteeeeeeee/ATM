#!/usr/bin/env python3
"""amplify-jup-short-blocked-clonehunt walk (brain_auditor #408, due 2026-12-28).

Walk scope (disposition): jup_yolo_mirrored SHORT blocked by quality gates
  SHORT-REGIME-GATE, SHORT-RSI-FLOOR-KNIFE, OVERSOLD-KNIFE, SHORT-CONTINUUM
EXCLUDES: COMBO-STALE / CONFLUENCE-EXPIRY (staleness=correctness), HOTSET-EXIT,
EXEC-BLOCK and every other gate (entry-quality only).

Bars (pnl_usdt units, AMOUNT=11.10, UNITS GUARD — never pnl_pct/leverage):
  (i)    n >= 20 walkable on 1m candles (30d window)
  (ii)   walk net > +$0.50 / 30d
  (iii)  WR >= 55%
  (iv)   fk <= 20% of live admitted jup SHORT winners
  (v)    7d/14d/30d same-sign
  (vi)   avg net/trade >= $0.01247 (fee bar)
  (vii)  zero live winners touched (walk = blocked setups only)
Default: NO-SHIP unless every bar clears. Read-only.
Usage: python3 analysis/jup_short_blocked_clonehunt_2026-12-28.py
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, '/root/.hermes/scripts')
from paths import *  # noqa

import psycopg2

AMOUNT = 11.10
MAX_HOLD_MIN = 240
ARM_PCT = 0.004
TRAIL_PCT = 0.002
HML_LEV = 5.0
CUT_LOSER_PNL = -4.00
FEE_BAR = 0.01247

QUALITY_GATES = ('SHORT-REGIME-GATE', 'SHORT-RSI-FLOOR-KNIFE',
                 'OVERSOLD-KNIFE', 'SHORT-CONTINUUM')

SHADOW_DB = os.path.join(HERMES_DATA, '..', 'brain', 'shadow_trades.db')
SIGNALS_DB = os.path.join(HERMES_DATA, 'signals_hermes_runtime.db')
CANDLES_DB = os.path.join(HERMES_DATA, 'candles.db')


def _to_ts(s):
    if isinstance(s, datetime):
        dt = s
    else:
        dt = datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def load_blocked():
    c = sqlite3.connect(f'file:{SHADOW_DB}?mode=ro', uri=True)
    try:
        ph = ','.join('?' * len(QUALITY_GATES))
        rows = c.execute(f"""
            SELECT id, signal_id, token, direction, created_at, gate_name, context
            FROM shadow_trades
            WHERE (source LIKE '%jup_yolo_mirrored%' OR signal_type LIKE '%jup_yolo_mirrored%')
              AND direction = 'SHORT'
              AND gate_blocked = 1
              AND gate_name IN ({ph})
              AND created_at >= datetime('now','-30 days')
            ORDER BY created_at
        """, list(QUALITY_GATES)).fetchall()
    finally:
        c.close()
    return rows


def load_prices(signal_ids):
    if not signal_ids:
        return {}
    c = sqlite3.connect(f'file:{SIGNALS_DB}?mode=ro', uri=True)
    try:
        ph = ','.join('?' * len(signal_ids))
        rows = c.execute(
            f"SELECT id, price FROM signals WHERE id IN ({ph})",
            list(signal_ids)).fetchall()
    finally:
        c.close()
    return {i: p for i, p in rows}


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
    if len(pre_rows) < 3 or not entry:
        return None
    trs, prev_close = [], None
    for _ts, h, l, cl in pre_rows[-14:]:
        h, l, cl = float(h), float(l), float(cl)
        tr = h - l if prev_close is None else max(h - l, abs(h - prev_close), abs(l - prev_close))
        trs.append(tr)
        prev_close = cl
    if not trs:
        return None
    return (sum(trs) / len(trs)) / entry * 100.0


def eff_sl_tp(atr_pct):
    if atr_pct is None:
        return 0.015, 0.015
    from tpsl_utils import compute_atr_sl_pct_norm, compute_atr_tp_pct_norm
    return (compute_atr_sl_pct_norm(atr_pct),
            compute_atr_tp_pct_norm(atr_pct))


def walk_one(token, entry, ts0):
    pre = load_candles(token, ts0 - 7200, ts0)
    post = load_candles(token, ts0, ts0 + MAX_HOLD_MIN * 60 + 120)
    post = [r for r in post if r[0] >= ts0]
    if not post or not pre:
        return None
    atr_pct = atr14_pct(pre, entry)
    sl, tp = eff_sl_tp(atr_pct)
    hml = max(0.5 * ((atr_pct or 0) / 100.0), abs(CUT_LOSER_PNL) / HML_LEV / 100.0)

    armed, peak_fav = False, 0.0
    exit_reason, exit_px = 'time_exit', entry
    for i, (ts, h, l, cl) in enumerate(post):
        if (ts - ts0) / 60.0 >= MAX_HOLD_MIN:
            break
        h, l, cl = float(h), float(l), float(cl)
        adv = (h - entry) / entry
        fav = (entry - l) / entry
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

    move = (entry - exit_px) / entry
    return dict(exit=exit_reason, move=move, pnl=AMOUNT * move, armed=armed)


def winner_profile_ok(context):
    """Early jup SHORT winner profile: meta_rsi 45-70, vol NORMAL/HIGH."""
    if not context:
        return True  # profile unenforceable -> do not silently drop
    try:
        ctx = json.loads(context) if isinstance(context, str) else context
    except Exception:
        return True
    rsi = ctx.get('meta_rsi', ctx.get('rsi'))
    vol = ctx.get('vol_regime', ctx.get('volatility_regime'))
    if rsi is not None:
        try:
            if not (45 <= float(rsi) <= 70):
                return False
        except (TypeError, ValueError):
            pass
    if vol is not None and str(vol).upper() not in ('NORMAL', 'HIGH', 'NONE', ''):
        return False
    return True


def main():
    blocked = load_blocked()
    prices = load_prices([r[1] for r in blocked if r[1]])
    now = datetime.now(timezone.utc)
    results, profile_filtered = [], 0
    for _sid, sig_id, token, direction, created, gate, context in blocked:
        if not winner_profile_ok(context):
            profile_filtered += 1
            continue
        entry = None
        if sig_id and sig_id in prices and prices[sig_id]:
            try:
                entry = float(prices[sig_id])
            except (TypeError, ValueError):
                entry = None
        ts0 = _to_ts(created)
        if entry is None:
            pre = load_candles(token, ts0 - 300, ts0 + 60)
            closes = [r for r in pre if r[0] <= ts0]
            if not closes:
                results.append(dict(token=token, created=created, nocandle=True))
                continue
            entry = float(closes[-1][3])
        w = walk_one(token, entry, ts0)
        if w is None:
            results.append(dict(token=token, created=created, nocandle=True))
            continue
        w.update(token=token, created=created, ts0=ts0, gate=gate, rsi=None)
        results.append(w)

    decided = [r for r in results if not r.get('nocandle')]

    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT token, pnl_usdt, DATE(open_time) FROM trades
        WHERE status='closed' AND direction='SHORT' AND pnl_usdt > 0
          AND signal LIKE '%%jup_yolo_mirrored%%'
          AND close_time > NOW() - INTERVAL '30 days'
    """)
    live_winners = cur.fetchall()
    cur.execute("""
        SELECT COUNT(*), COALESCE(SUM(pnl_usdt),0) FROM trades
        WHERE status='closed' AND direction='SHORT'
          AND signal LIKE '%%jup_yolo_mirrored%%'
          AND close_time > NOW() - INTERVAL '30 days'
    """)
    live_n, live_net = cur.fetchone()
    conn.close()

    blocked_days = {(r['token'], str(r['created'])[:10]) for r in decided}
    fk_n = sum(1 for t, _p, d in live_winners if (t, str(d)[:10]) in blocked_days)

    def win_net(days):
        cut = (now - timedelta(days=days)).timestamp()
        return sum(r['pnl'] for r in decided if r['ts0'] >= cut)

    net30 = sum(r['pnl'] for r in decided)
    n = len(decided)
    wins = sum(1 for r in decided if r['pnl'] > 0)
    wr = 100.0 * wins / n if n else 0.0
    fk_pct = (fk_n / len(live_winners) * 100) if live_winners else 0.0
    avg_net = net30 / n if n else 0.0
    exits, by_gate = {}, {}
    for r in decided:
        exits[r['exit']] = exits.get(r['exit'], 0) + 1
        by_gate[r['gate']] = by_gate.get(r['gate'], 0) + 1
    tokens = sorted({r['token'] for r in decided})

    half = sorted(decided, key=lambda r: r['ts0'])
    mid = len(half) // 2
    early = sum(r['pnl'] for r in half[:mid])
    late = sum(r['pnl'] for r in half[mid:])

    bars = {
        'i_n_ge_20': n >= 20,
        'ii_net_gt_0_50': net30 > 0.50,
        'iii_wr_ge_55': wr >= 55.0,
        'iv_fk_le_20': fk_pct <= 20.0,
        'v_same_sign': (win_net(7) > 0, win_net(14) > 0, net30 > 0),
        'vi_fee_bar': avg_net >= FEE_BAR,
        'vii_no_live_winners_touched': True,
    }
    all_pass = (bars['i_n_ge_20'] and bars['ii_net_gt_0_50']
                and bars['iii_wr_ge_55'] and bars['iv_fk_le_20']
                and all(bars['v_same_sign']) and bars['vi_fee_bar'])

    out = dict(
        cohort_raw=len(blocked), profile_filtered=profile_filtered,
        n_decided=n,
        nocandle=sum(1 for r in results if r.get('nocandle')),
        net30=round(net30, 2), wins=wins, wr=round(wr, 1),
        avg_net_per_trade=round(avg_net, 5),
        win_7d=round(win_net(7), 2), win_14d=round(win_net(14), 2),
        halves=dict(early=round(early, 2), late=round(late, 2)),
        exits=exits, by_gate=by_gate,
        n_tokens=len(tokens), tokens=tokens,
        fk_n=fk_n, live_winners=len(live_winners), fk_pct=round(fk_pct, 1),
        live_n=int(live_n), live_net=round(float(live_net), 2),
        bars=bars, all_pass=all_pass,
        verdict='SHIP-candidate' if all_pass else 'CLOSE NO-SHIP',
        timestamp=now.isoformat(),
    )
    print(json.dumps(out, indent=1))
    out_path = os.path.join(HERMES_DATA, '..', 'brain',
                            'jup_short_blocked_clonehunt_result.json')
    with open(out_path, 'w') as f:
        json.dump(out, f, indent=2)
    print(f'written {out_path}')


if __name__ == '__main__':
    main()
