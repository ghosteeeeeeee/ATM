#!/usr/bin/env python3
"""ARM-BE-STOP refresh — re-measure the post-arm breakeven stop on the CURRENT book.

Prior art: brain/verdicts/2026-10-17_arm-breakeven-stop.md (30d Oct candle OOS,
UNIVERSE +5.94 / fk 16.5%, non-EXTREME +3.46 / fk 9.7% = PASS, pre-registered,
NOT live: ARM_BE_SHADOW_ENABLED=True, needs CEO GO + v6 exit-stack).

Why re-measure: the verdict is 75d old and the exit stack changed under it
(PREARM_LOCK_ENFORCE went OFF 2026-11-22, BE_ARM_PEAK_PCT moved to 2.5%),
so the CEO GO number must come from the live book, not October.

Mechanism simulated: once unleveraged fav >= +0.40% (PM_TRAIL_ACTIVATE),
if price ever returns to <= entry, exit at breakeven (pnl 0). Trades that
never arm, or never round-trip, keep their actual outcome.

Units: pnl_usdt throughout (unleveraged on notional) — no pnl_pct anywhere.
Usage:
  python3 arm_be_refresh_2027_01_01.py            # 14d
  python3 arm_be_refresh_2027_01_01.py 30         # 30d
  python3 arm_be_refresh_2027_01_01.py --selfcheck
"""
import sqlite3
import sys
import time

import psycopg2

CANDLES = "/root/.hermes/data/candles.db"
ARM = 0.004  # MFE_EXIT / PM_TRAIL arm, unleveraged fraction
SKIP_SIGNAL_PREFIX = ("volume",)  # verdict: keep volume- family OUT
SKIP_REGIME = ("EXTREME",)  # verdict: non-EXTREME is the clean scope


def load_trades(days):
    conn = psycopg2.connect(host="/var/run/postgresql", database="brain", user="postgres")
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, token, signal, direction, entry_price, exit_price,
               pnl_usdt, volatility_regime, open_time, close_time, mfe_pct
        FROM trades
        WHERE status='closed' AND close_time > NOW() - INTERVAL '%s days'
        ORDER BY close_time
        """
        % int(days),
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def simulate(cdb, token, direction, entry, t_open, t_close):
    """Walk 1m CLOSE path (same convention as analysis/arm_breakeven_stop_2026-10-17.py:
    close-only avoids intra-bar high/low ordering ambiguity; arm candle skips BE check).
    Return (armed, crossed)."""
    lo = int(t_open.timestamp())
    hi = min(int(t_close.timestamp()), lo + 24 * 60 * 60)
    rows = cdb.execute(
        "SELECT ts, close FROM candles_1m WHERE token=? AND ts>=? AND ts<=? ORDER BY ts",
        (token, lo, hi),
    ).fetchall()
    if not rows:
        return None
    long_ = direction.upper() == "LONG"
    armed = False
    for _ts, close in rows:
        if close is None or entry in (0, None):
            continue
        lp = ((close - entry) / entry) if long_ else ((entry - close) / entry)
        if not armed:
            if lp >= ARM:
                armed = True
            continue
        if lp <= 0.0:
            return True, True
    return armed, False


def run(days, scope):
    trades = load_trades(days)
    cdb = sqlite3.connect("file:" + CANDLES + "?mode=ro", uri=True)
    n_armed = fired = fk = armed_winners = 0
    net_actual = net_cf = 0.0
    save = cost = 0.0
    missing = 0
    by_sig = {}
    for (tid, token, sig, direc, entry, exitp, pnl, regime, ot, ct, mfe) in trades:
        if scope == "non-ext":
            if regime in SKIP_REGIME:
                continue
            if sig.lower().startswith(SKIP_SIGNAL_PREFIX):
                continue
        res = simulate(cdb, token, direc, float(entry), ot, ct)
        if res is None:
            missing += 1
            continue
        armed, crossed = res
        if not armed:
            continue
        n_armed += 1
        pnl = float(pnl)
        net_actual += pnl
        # winner by unleveraged price move (same units basis as end_u = pnl_pct/lev)
        if exitp is not None and entry:
            pm = (float(exitp) - float(entry)) / float(entry)
            if direc.upper() == "SHORT":
                pm = -pm
        else:
            pm = pnl
        if pm > 0:
            armed_winners += 1
        if crossed:
            fired += 1
            net_cf += 0.0  # BE fill
            d = by_sig.setdefault(sig, [0, 0.0])
            d[0] += 1
            d[1] += -pnl  # benefit = BE(0) - actual
            if pm > 0:
                fk += 1
                cost += pnl
            else:
                save += -pnl
        else:
            net_cf += pnl
    cdb.close()
    fk_pct = 100.0 * fk / armed_winners if armed_winners else 0.0
    print(f"scope={scope} days={days}")
    print(f"  armed trades          : {n_armed} (no-candle {missing})")
    print(f"  armed winners         : {armed_winners}")
    print(f"  ARM-BE fires          : {fired} (loser-fires saved {save:+.2f}, winner-fk cost {cost:+.2f})")
    print(f"  fk (armed winners cut): {fk} = {fk_pct:.1f}% of ARMED WINNERS (bar <=20%)")
    print(f"  actual net  $         : {net_actual:+.2f}")
    print(f"  counterfactual net $  : {net_cf:+.2f}")
    print(f"  DELTA (cf - actual) $ : {net_cf - net_actual:+.2f}")
    bars = {
        "fk<=20%": fk_pct <= 20.0,
        "net>0": (net_cf - net_actual) > 0,
        "fires>=5": fired >= 5,
    }
    print(f"  bars: {bars} -> {'PASS' if all(bars.values()) else 'FAIL'}")
    if by_sig:
        top = sorted(by_sig.items(), key=lambda kv: -abs(kv[1][1]))[:6]
        print("  fires by signal (n, net-delta $): " +
              ", ".join(f"{k} {v[0]}/{v[1]:+.2f}" for k, v in top))


def selfcheck():
    # Deterministic synthetic: LONG armed at +0.5% then falls through entry.
    class Fake:
        def __init__(self, rows):
            self._rows = rows

        def execute(self, q, p):
            rows = self._rows

            class R:
                def fetchall(inner):
                    return rows

            return R()

    rows = [(1, 101.0), (2, 100.4), (3, 99.5)]  # arm then cross
    armed, crossed = simulate(Fake(rows), "X", "LONG", 100.0,
                              __import__("datetime").datetime(2027, 1, 1),
                              __import__("datetime").datetime(2027, 1, 1, 0, 10))
    assert armed and crossed, "armed+cross case failed"
    rows2 = [(1, 99.5), (2, 100.6)]  # arms after dip, never crosses post-arm
    armed2, crossed2 = simulate(Fake(rows2), "X", "LONG", 100.0,
                                __import__("datetime").datetime(2027, 1, 1),
                                __import__("datetime").datetime(2027, 1, 1, 0, 10))
    assert armed2 and not crossed2, "armed-no-cross case failed"
    rows3 = [(99.5, 99.0)]  # never arms
    armed3, _ = simulate(Fake(rows3), "X", "LONG", 100.0,
                         __import__("datetime").datetime(2027, 1, 1),
                         __import__("datetime").datetime(2027, 1, 1, 0, 10))
    assert not armed3, "never-arm case failed"
    print("selfcheck PASS (3 cases)")


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        selfcheck()
        sys.exit(0)
    days = 14
    for a in sys.argv[1:]:
        if a.isdigit():
            days = int(a)
    t0 = time.time()
    run(days, "universe")
    run(days, "non-ext")
    print(f"elapsed {time.time()-t0:.1f}s")
