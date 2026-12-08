#!/usr/bin/env python3
"""ai-trader-chop runnable check — drives the PURE evaluate() core.

Row shape: (ts, high, low, close) — the structure_analysis.zigzag format.
Fixture: support 50,000 (round grid), resistance 50,800 (passed as a
swing), ATR15=200 (0.4%) → arrival window eps = 0.12%, break band = 100.

  A  LONG fires: price 50,040 on a confirmed touch+bounce off 50,000
  B  no recent touch (the last bars never reached the level) → None
  C  touch but NO bounce (price still sitting on the level) → the
     wick-in case → None
  D  a close below 50,000−100 = the break happened → level retired → None
  E  spike active (an active leg = ai-trader-auto's turf) → None
  F  an armed ladder rung on the line = zone taken → None
  G  SHORT mirror at the resistance, TP at the support
  H  thin box (TP < 0.4% away) → None

analysis/test_ai_trader_chop.py — CEO 2026-12-04 (the 4-tap bounces).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
from signals.ai_trader_chop import evaluate

SUP, RES = 50000.0, 50800.0
ATR15 = 200.0
PRICE = 50040.0


def mk(rows):
    """rows: [(high, low, close)] → (ts, high, low, close)"""
    return [(1764000000 + i * 60, h, l, c) for i, (h, l, c) in enumerate(rows)]


def base_rows():
    """24h: quiet body, 2 resistance taps (kept outside the tail window),
    6 support-touch bars (the last 5 get replaced per case)."""
    body = [(50250.0, 50150.0, 50200.0)] * 1432          # away from both levels
    touches_hi = [(50810.0, 50700.0, 50750.0)] * 2       # wick-taps the resistance
    touches_lo = [(50100.0, 49990.0, 50050.0)] * 7       # support taps — ≥2 must
    return body + touches_hi + touches_lo                 # survive tail() replacing 5


def tail(rows, last5):
    """Replace the last 5 bars (the rejection window)."""
    return rows[:-5] + last5


def ev(rows, price=PRICE, spike=False, rungs=(), highs=(RES,)):
    return evaluate(mk(rows), [], list(highs), price, ATR15, spike, list(rungs))


def main():
    # A — the confirmed LONG
    rows = tail(base_rows(), [
        (50060.0, 50035.0, 50038.0),
        (50055.0, 50030.0, 50032.0),
        (50050.0, 49990.0, 50010.0),   # the touch: low 49,990
        (50045.0, 50020.0, 50025.0),
        (50060.0, 50035.0, 50040.0),   # rejection: close back up
    ])
    a = ev(rows)
    assert a and a['direction'] == 'LONG', f"A: {a}"
    assert a['tp'] == RES and a['level'] == SUP, a
    assert a['taps'] >= 2 and 55 <= a['confidence'] <= 85, a
    assert a['tp_pct'] >= 0.4, a

    # B — no recent touch: the last 5 bars never reached the level
    rows_b = tail(base_rows(), [(50250.0, 50200.0, 50230.0)] * 5)
    b = ev(rows_b)
    assert b is None, f"B: {b}"

    # C — the wick-in: the touch happened but the close never bounced away
    rows_c = tail(base_rows(), [
        (50250.0, 50200.0, 50240.0),
        (50250.0, 50200.0, 50240.0),
        (50250.0, 49990.0, 50000.0),   # touch, close AT the level
        (50030.0, 49995.0, 50002.0),
        (50010.0, 49985.0, 50005.0),   # still sitting there (price 50,005)
    ])
    c = ev(rows_c, price=50005.0)
    assert c is None, f"C(wick-in must not fire): {c}"

    # D — the break: a close 100+ below the support retires it
    rows_d = base_rows() + [(49950.0, 49880.0, 49890.0)] * 3    # closes < 49,900
    rows_d = rows_d[-1440:]
    d = ev(rows_d)
    assert d is None, f"D(retired): {d}"

    # E — active leg = ai-trader-auto's turf
    e = ev(tail(base_rows(), [
        (50060.0, 49990.0, 50010.0),
        (50070.0, 50030.0, 50065.0),
        (50075.0, 50040.0, 50055.0),
        (50080.0, 50045.0, 50050.0),
        (50085.0, 50040.0, 50042.0),
    ]), spike=True)
    assert e is None, f"E(spike): {e}"

    # F — zone claim: an armed rung sits on the support
    f = ev(tail(base_rows(), [
        (50060.0, 49990.0, 50010.0),
        (50070.0, 50030.0, 50065.0),
        (50075.0, 50040.0, 50055.0),
        (50080.0, 50045.0, 50050.0),
        (50085.0, 50040.0, 50042.0),
    ]), rungs=[50010.0])
    assert f is None, f"F(zone taken): {f}"

    # G — the SHORT mirror: rejection at the resistance, TP at the support
    g = ev(tail(base_rows(), [
        (50780.0, 50750.0, 50760.0),
        (50790.0, 50760.0, 50770.0),
        (50810.0, 50775.0, 50780.0),   # the touch: high 50,810
        (50795.0, 50765.0, 50770.0),
        (50775.0, 50745.0, 50760.0),   # rejection: close back down
    ]), price=50760.0)
    assert g and g['direction'] == 'SHORT', f"G: {g}"
    assert g['level'] == RES and g['tp'] == SUP and g['tp_pct'] >= 0.4, g

    # G2 — the SHORT side's zone claim
    g2 = ev(tail(base_rows(), [
        (50810.0, 50775.0, 50780.0),
        (50795.0, 50765.0, 50770.0),
        (50790.0, 50760.0, 50765.0),
        (50795.0, 50770.0, 50775.0),
        (50790.0, 50755.0, 50760.0),
    ]), price=50760.0, rungs=[50790.0])
    assert g2 is None, f"G2(zone taken): {g2}"

    # H — the box too thin to pay: resistance 190 away → TP < 0.4%.
    # Built without the high-tap pollution: body taps 50,230, never closes above 50,330.
    rows_h = ([(50250.0, 50150.0, 50200.0)] * 1432 +
              [(50100.0, 49990.0, 50050.0)] * 6)
    h = ev(tail(rows_h, [
        (50060.0, 49990.0, 50010.0),
        (50070.0, 50030.0, 50065.0),
        (50075.0, 50040.0, 50055.0),
        (50080.0, 50045.0, 50050.0),
        (50085.0, 50040.0, 50042.0),
    ]), highs=(50230.0,))
    assert h is None, f"H(thin box): {h}"

    print("ai-trader-chop: PASS — fires only on confirmed rejections at "
          "established levels; wick-in, break-retire, spike, zone-claim "
          "and thin-box all refuse")


if __name__ == "__main__":
    main()
