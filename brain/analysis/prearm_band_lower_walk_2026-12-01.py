#!/usr/bin/env python3
"""prearm-band-lower-candle-OOS walk (brain_auditor, deadline 2026-12-01).

Counterfactual: PREARM_LOCK_THR_PCT 0.25 -> 0.10.
Fire rule (mirrors position_manager.py:4798): running peak-fav in [0.10, 0.40)
and price returns to entry (fav <= 0) -> CF exit at entry => pnl_usdt 0.
delta_usdt = 0 - actual_pnl_usdt per fired trade (pnl_usdt units, #193 guard).
fk = fired winners / winners in window.

Bars: 14d net >= +$1.00 AND fk < 20% AND 30d net same-sign (>=0).
Default NO SHIP.
"""
import sys, sqlite3, datetime, argparse
import psycopg2

ARM = 0.40
THR_NEW = 0.10
THR_OLD = 0.25


def load_trades(since_days):
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT id, token, direction, entry_price, pnl_usdt, amount_usdt,
               open_time, close_time, signal, exit_reason, trailing_activated,
               mfe_pct, status
        FROM trades
        WHERE status='closed' AND close_time > NOW() - INTERVAL '%s days'
        ORDER BY open_time
    """ % since_days)
    rows = cur.fetchall()
    conn.close()
    return rows


def walk(rows, db, thr=THR_NEW, arm=ARM):
    fired, never_fired = [], []
    for (tid, tok, direc, entry, pnl_usdt, amt, ot, ct, sig, exr, trail, mfe, st) in rows:
        if not entry or pnl_usdt is None:
            continue
        entry = float(entry)
        ts0 = int(ot.replace(tzinfo=datetime.timezone.utc).timestamp())
        ts1 = int(ct.replace(tzinfo=datetime.timezone.utc).timestamp())
        cands = list(db.execute(
            "SELECT high, low FROM candles_1m WHERE token=? AND ts>=? AND ts<=? ORDER BY ts",
            (tok, ts0, ts1 + 60)))
        if not cands:
            continue
        peak = 0.0
        fire = False
        for hi, lo in cands:
            if direc == 'LONG':
                fav = (hi / entry - 1) * 100
                fav_now = (lo / entry - 1) * 100  # worst in candle; return-to-entry if low<=entry
                ret = lo <= entry
            else:
                fav = (1 - lo / entry) * 100
                fav_now = (hi / entry - 1) * 100
                ret = hi >= entry
            if fav > peak:
                peak = fav
            # fire: peak reached band and price back at/below entry, never armed
            if thr <= peak < arm and ret:
                fire = True
                break
        rec = dict(tid=tid, tok=tok, sig=sig, exr=exr, direc=direc,
                   peak=peak, mfe=float(mfe) if mfe is not None else None,
                   actual=float(pnl_usdt), trail=bool(trail), fire=fire)
        (fired if fire else never_fired).append(rec)
    return fired, never_fired


def summarize(fired, all_rows_label, n_all):
    winners = [r for r in fired if r['actual'] > 0]
    losers = [r for r in fired if r['actual'] <= 0]
    net = -sum(r['actual'] for r in fired)  # CF exit at entry => save losers, kill winners
    # winner-kill rate over ALL winners in window (fk bar = fired winners / winners)
    # callers pass winner count separately
    print(f"{all_rows_label}: fired={len(fired)} (winners killed={len(winners)}, "
          f"losers saved={len(losers)}) CF-net={net:+.2f} pnl_usdt "
          f"(saved {-sum(r['actual'] for r in losers):+.2f}, killed {sum(r['actual'] for r in winners):+.2f})")
    return net, len(winners)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--selfcheck', action='store_true')
    args = ap.parse_args()

    if args.selfcheck:
        # synthetic: LONG entry 100, high reaches 100.15 (0.15), then low 100 -> fire
        entry = 100.0
        peak = 0.0
        fire = False
        for hi, lo in [(100.10, 100.01), (100.15, 99.99)]:
            fav = (hi / entry - 1) * 100
            ret = lo <= entry
            if fav > peak:
                peak = fav
            if THR_NEW <= peak < ARM and ret:
                fire = True
                break
        assert fire and abs(peak - 0.15) < 1e-9, (fire, peak)
        # no-fire: never reaches 0.10
        peak, fire = 0.0, False
        for hi, lo in [(100.05, 100.01)]:
            fav = (hi / entry - 1) * 100
            ret = lo <= entry
            peak = max(peak, fav)
            if THR_NEW <= peak < ARM and ret:
                fire = True
        assert not fire, "0.05 peak must not fire"
        # no-fire: armed (peak >= 0.40) then return — band excludes armed
        peak, fire = 0.0, False
        for hi, lo in [(100.50, 99.90)]:
            fav = (hi / entry - 1) * 100
            ret = lo <= entry
            peak = max(peak, fav)
            if THR_NEW <= peak < ARM and ret:
                fire = True
        assert not fire, "armed peak must not fire in band"
        print("selfcheck PASS")
        return

    db = sqlite3.connect('file:/root/.hermes/data/candles.db?mode=ro', uri=True)
    for days in (7, 14, 30):
        rows = load_trades(days)
        fired, _ = walk(rows, db)
        winners_all = sum(1 for r in rows if r[4] is not None and float(r[4]) > 0)
        net, wk = summarize(fired, f"{days}d", len(rows))
        fk = 100.0 * wk / winners_all if winners_all else 0.0
        print(f"  winners_all={winners_all} fk={fk:.1f}%  "
              f"{'FK-FAIL' if fk >= 20 else 'fk-pass'} | "
              f"{'NET-PASS' if (days == 14 and net >= 1.0) or (days == 30 and net >= 0) or (days == 7 and net >= 0) else 'net-check'} "
              f"(bar: 14d>=+1.00, 30d same-sign>=0, fk<20)")
    db.close()


if __name__ == '__main__':
    main()
