#!/usr/bin/env python3
"""confirmation_deferral_cf — shadow-confirmation-entry-deferral counterfactual.

Registered disposition shadow-confirmation-entry-deferral (brain_auditor #389,
due 2026-12-22). PRODUCER-BACKEND: post-hoc candle walk over closed PG trades
(no pipeline wiring, no live behavior). Bars are pre-registered in the
disposition and must NOT be moved post-data.

Question: if we had DEFERRED each entry until price moved +0.25% (LONG) /
-0.25% (SHORT) vs entry price within 15m of open (else skipped), what would
the book look like vs taking every signal immediately?

Cohorts (per closed trade, anchor = entry_price, trigger = +-0.25%):
  SKIP      no trigger within 15m  -> counterfactual pnl = 0
  CONFIRMED trigger inside [open, close) -> entry at trigger, same exit_price
  LATE      trigger at/after close_time -> counted as SKIP (0). The actual
            exit pre-dates the counterfactual entry, so no outcome exists in
            this window. Documented approximation, understates confirmed n.

Bars (pre-registered #389, all four must pass; KILL if n<50 or arm_conf<=arm_imm):
  (i)   confirmed-cohort arm rate >= immediate +15pp
        (arm = +0.40% favorable from OWN entry; confirmed measured from
        trigger to min(close, open+8h) via 1m candles; immediate = mfe_pct>=0.40,
        NULL mfe excluded from both denominators and reported)
  (ii)  net-of-fee counterfactual >= actual by >= +$1.00 over n>=50
        (fee = $0.0185/trade flat, pre-registered; pnl_usdt units, never pnl_pct)
  (iii) split-half same sign on (conf_net - actual_net)
  (iv)  skipped share of actual winners <= 20%

Units: pnl_usdt (unleveraged on notional). conf_pnl derived from prices:
  dir=+1 LONG  conf_move = (exit - trigger)/trigger
  dir=-1 SHORT conf_move = (trigger - exit)/trigger
  conf_pnl = amount_usdt * conf_move   (same basis as stored pnl_usdt)
"""
import argparse
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, '/root/.hermes/scripts')
from paths import *  # noqa

import psycopg2
import sqlite3

FEE_PER_TRADE = 0.0185          # pre-registered #389
TRIGGER_PCT = 0.0025            # +-0.25%
ARM_PCT = 0.0040                # trail arm +0.40% from own entry
CONFIRM_WINDOW_S = 900          # 15m
ARM_CAP_S = 8 * 3600            # 8h
BAR_N = 50
BAR_ARM_PP = 0.15
BAR_NET_USD = 1.00
BAR_WINNER_SKIP = 0.20


def _epoch(ts):
    if ts is None:
        return None
    if isinstance(ts, datetime):
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return ts.timestamp()
    return float(ts)


def load_trades(days):
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT id, token, direction, entry_price, exit_price, amount_usdt,
               pnl_usdt, mfe_pct, open_time, close_time
        FROM trades
        WHERE status='closed'
          AND close_time > NOW() - INTERVAL '%d days'
          AND amount_usdt > 0 AND entry_price > 0 AND exit_price > 0
        ORDER BY open_time
    """ % days)
    rows = cur.fetchall()
    conn.close()
    return rows


class CandleBook:
    """1m candle lookup from candles.db, batched per token."""

    def __init__(self, db_path=None):
        self.db = sqlite3.connect(db_path or os.path.join(HERMES_DATA, 'candles.db'))
        self._cache = {}

    def range(self, token, t0, t1):
        key = (token, int(t0), int(t1))
        if key in self._cache:
            return self._cache[key]
        cur = self.db.execute(
            "SELECT ts, high, low FROM candles_1m WHERE token=? AND ts>=? AND ts<? ORDER BY ts",
            (token, int(t0), int(t1)))
        out = cur.fetchall()
        self._cache[key] = out
        return out

    def close(self):
        self.db.close()


def evaluate(trades, candles, fee=FEE_PER_TRADE):
    """Pure evaluation. trades: rows from load_trades.
    candles: object with .range(token, t0, t1) -> [(ts, high, low), ...]."""
    recs = []
    no_candle = 0
    for (tid, token, direction, entry, exit_, amt, pnl, mfe, ot, ct) in trades:
        entry, exit_, amt = float(entry), float(exit_), float(amt)
        pnl = float(pnl) if pnl is not None else None
        mfe = float(mfe) if mfe is not None else None
        if entry <= 0 or exit_ <= 0 or amt <= 0:
            continue
        ots, cts = _epoch(ot), _epoch(ct)
        if ots is None or cts is None:
            continue
        is_long = str(direction).upper() == 'LONG'
        d = 1.0 if is_long else -1.0
        trigger = entry * (1.0 + (TRIGGER_PCT if is_long else -TRIGGER_PCT))

        # confirmation window: containing 1m candle .. +15m (include the
        # partial candle that spans open_time, else its post-open high is missed)
        win = candles.range(token, int(ots // 60 * 60), ots + CONFIRM_WINDOW_S)
        if not win:
            no_candle += 1
            continue
        trig_ts = None
        for ts, hi, lo in win:
            if is_long and hi >= trigger:
                trig_ts = ts
                break
            if (not is_long) and lo <= trigger:
                trig_ts = ts
                break

        actual_move = d * (exit_ - entry) / entry
        actual_pnl = pnl  # stored, rounded 2dp — use as-is (units rule: pnl_usdt)

        if trig_ts is None or trig_ts >= cts:
            # SKIP (incl. LATE): no in-trade confirmation
            recs.append(dict(
                id=tid, token=token, direction=direction, cohort='skip',
                actual_pnl=float(actual_pnl or 0.0), conf_pnl=0.0,
                actual_arm=(None if mfe is None else float(mfe) >= 0.40),
                conf_arm=None, winner=float(actual_pnl or 0.0) > 0,
                mfe_null=(mfe is None),
            ))
            continue

        conf_move = d * (exit_ - trigger) / trigger
        conf_pnl = amt * conf_move

        # confirmed arm: favorable move from TRIGGER reaches +0.40% before close/cap
        arm_end = min(cts, ots + ARM_CAP_S)
        conf_arm = False
        if arm_end > trig_ts:
            walk = candles.range(token, int(trig_ts // 60 * 60), arm_end + 60)
            lvl = trigger * (1.0 + (ARM_PCT if is_long else -ARM_PCT))
            for ts, hi, lo in walk:
                if ts + 60 <= trig_ts:
                    continue  # candle fully before trigger
                if is_long and hi >= lvl:
                    conf_arm = True
                    break
                if (not is_long) and lo <= lvl:
                    conf_arm = True
                    break
        recs.append(dict(
            id=tid, token=token, direction=direction, cohort='confirmed',
            actual_pnl=float(actual_pnl or 0.0), conf_pnl=float(conf_pnl),
            actual_arm=(None if mfe is None else float(mfe) >= 0.40),
            conf_arm=conf_arm, winner=float(actual_pnl or 0.0) > 0,
            mfe_null=(mfe is None),
        ))

    n = len(recs)
    conf = [r for r in recs if r['cohort'] == 'confirmed']
    skip = [r for r in recs if r['cohort'] == 'skip']
    actual_net = sum(r['actual_pnl'] for r in recs) - n * fee
    conf_net = sum(r['conf_pnl'] for r in conf) - len(conf) * fee
    delta = conf_net - actual_net

    imm_arm_rows = [r for r in recs if r['actual_arm'] is not None]
    arm_imm = (sum(1 for r in imm_arm_rows if r['actual_arm']) / len(imm_arm_rows)
               if imm_arm_rows else None)
    arm_conf = (sum(1 for r in conf if r['conf_arm']) / len(conf)) if conf else None

    winners = [r for r in recs if r['winner']]
    skipped_winners = [r for r in winners if r['cohort'] == 'skip']
    winner_skip_rate = (len(skipped_winners) / len(winners)) if winners else None

    # split-half same sign on delta (by trade order)
    half = n // 2
    d1 = (sum(r['conf_pnl'] for r in recs[:half] if r['cohort'] == 'confirmed')
          - sum(r['actual_pnl'] for r in recs[:half]) - fee * sum(
              1 for r in recs[:half] if r['cohort'] == 'confirmed')
          + fee * half)
    d2 = delta - d1

    arm_delta = (arm_conf - arm_imm) if (arm_conf is not None and arm_imm is not None) else None

    bars = {}
    bars['n'] = n >= BAR_N
    bars['i_arm'] = arm_delta is not None and arm_delta >= BAR_ARM_PP
    bars['ii_net'] = n >= BAR_N and delta >= BAR_NET_USD
    bars['iii_split'] = (d1 > 0 and d2 > 0) or (d1 < 0 and d2 < 0)
    bars['iv_winner_skip'] = winner_skip_rate is not None and winner_skip_rate <= BAR_WINNER_SKIP
    kill = n < BAR_N or (arm_conf is not None and arm_imm is not None and arm_conf <= arm_imm)

    verdict = 'KILL' if kill else ('SHIP' if all(bars.values()) else 'NO-SHIP (bars fail)')

    return dict(
        n=n, n_conf=len(conf), n_skip=len(skip), no_candle=no_candle,
        mfe_null=sum(1 for r in recs if r['mfe_null']),
        actual_net=round(actual_net, 4), conf_net=round(conf_net, 4),
        delta=round(delta, 4), d1=round(d1, 4), d2=round(d2, 4),
        arm_imm=arm_imm, arm_conf=arm_conf, arm_delta=arm_delta,
        n_winners=len(winners), n_skipped_winners=len(skipped_winners),
        winner_skip_rate=winner_skip_rate,
        bars=bars, kill=kill, verdict=verdict,
        recs=recs,
    )


def selfcheck():
    """Synthetic fixture — asserts catch formula/bar regressions."""
    class FakeCandles:
        def __init__(self, data):
            self.data = data  # {token: [(ts,high,low)]}

        def range(self, token, t0, t1):
            return [r for r in self.data.get(token, []) if t0 <= r[0] < t1]

    # Trade A: LONG confirms at +0.25%, runs to +1.0% -> arm both, conf slightly worse
    # entry 100, trigger 100.25, exit 101.0
    # actual pnl (amt 11.10): 11.10*0.01 = 0.111 ; conf: 11.10*(101-100.25)/100.25 = 0.0830
    t0 = 1_800_000_000
    trades = [
        ('A', 'AAA', 'LONG', 100.0, 101.0, 11.10, 0.11, 1.0, t0, t0 + 600),
        # Trade B: LONG never confirms (high stays < 100.25), loses -0.10
        ('B', 'BBB', 'LONG', 100.0, 99.0, 11.10, -0.11, 0.1, t0, t0 + 600),
        # Trade C: SHORT confirms (low <= 99.75), wins
        ('C', 'CCC', 'SHORT', 100.0, 99.0, 11.10, 0.11, 0.8, t0, t0 + 600),
    ]
    candles = FakeCandles({
        'AAA': [(t0 + 60, 100.5, 100.0), (t0 + 120, 101.1, 100.4)],
        'BBB': [(t0 + 60, 100.1, 99.5), (t0 + 120, 99.4, 99.0)],
        'CCC': [(t0 + 60, 100.0, 99.70), (t0 + 120, 99.2, 98.9)],
    })
    r = evaluate(trades, candles, fee=0.0185)

    # A confirmed, B skip, C confirmed
    assert r['n_conf'] == 2 and r['n_skip'] == 1, r
    a = next(x for x in r['recs'] if x['id'] == 'A')
    b = next(x for x in r['recs'] if x['id'] == 'B')
    c = next(x for x in r['recs'] if x['id'] == 'C')
    # A: conf entry 100.25, exit 101 -> move 0.748% -> 11.10*0.00748 = 0.0830
    assert abs(a['conf_pnl'] - 11.10 * (101.0 - 100.25) / 100.25) < 1e-9, a
    assert a['actual_arm'] is True and a['conf_arm'] is True, a
    # B skipped, conf_pnl 0
    assert b['cohort'] == 'skip' and b['conf_pnl'] == 0.0, b
    # C SHORT: trigger 99.75, exit 99 -> conf_move = (99.75-99)/99.75 > 0
    assert c['conf_pnl'] > 0 and c['conf_arm'] is True, c
    # actual_net vs conf_net both finite
    assert isinstance(r['actual_net'], float) and isinstance(r['conf_net'], float)
    # verdict is one of the three
    assert r['verdict'] in ('SHIP', 'NO-SHIP (bars fail)', 'KILL'), r['verdict']
    # winner skip rate: winners A(0.11), C(0.11); none skipped -> 0.0
    assert r['winner_skip_rate'] == 0.0, r
    # LATE case: trigger after close -> skip
    trades_late = [('D', 'DDD', 'LONG', 100.0, 99.5, 11.10, -0.06, 0.1, t0, t0 + 60)]
    candles_late = FakeCandles({'DDD': [(t0 + 120, 101.0, 100.0)]})  # trigger at +2m > close +1m
    rl = evaluate(trades_late, candles_late)
    assert rl['n_skip'] == 1 and rl['n_conf'] == 0, rl
    print('SELFcheck PASS')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', type=int, default=14)
    ap.add_argument('--selfcheck', action='store_true')
    args = ap.parse_args()

    if args.selfcheck:
        selfcheck()
        return 0

    trades = load_trades(args.days)
    book = CandleBook()
    try:
        r = evaluate(trades, book)
    finally:
        book.close()

    print(f"=== confirmation-entry deferral CF ({args.days}d, n={r['n']}) ===")
    print(f"cohorts: confirmed={r['n_conf']} skip={r['n_skip']} no_candle={r['no_candle']} mfe_null={r['mfe_null']}")
    print(f"actual_net={r['actual_net']}  conf_net={r['conf_net']}  delta={r['delta']}  "
          f"(h1 {r['d1']} / h2 {r['d2']})")
    ai = f"{r['arm_imm']:.1%}" if r['arm_imm'] is not None else 'n/a'
    ac = f"{r['arm_conf']:.1%}" if r['arm_conf'] is not None else 'n/a'
    ad = f"{r['arm_delta']:+.1%}" if r['arm_delta'] is not None else 'n/a'
    print(f"arm: immediate={ai} confirmed={ac} delta={ad} (bar +15pp)")
    ws = f"{r['winner_skip_rate']:.1%}" if r['winner_skip_rate'] is not None else 'n/a'
    print(f"winners={r['n_winners']} skipped_winners={r['n_skipped_winners']} rate={ws} (bar <=20%)")
    print("bars:", {k: bool(v) for k, v in r['bars'].items()})
    print(f"VERDICT: {r['verdict']}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
