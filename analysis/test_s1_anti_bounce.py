#!/usr/bin/env python3
"""S1 anti-bounce gate check — drives the REAL _s1_gate.

Deterministic: the 60-min extreme is patched to (50000, 50400).

  A  shadow mode (S1_ENFORCED=False): a qualifying short logs
     WOULD-BLOCK and STILL PROCEEDS (returns None)
  B  enforced: the same order DEFERS (the dict, state untouched)
  C  enforced: a non-qualifying retrace passes (returns None)
  D  enforced: a LONG never reaches the gate (the proven-harmful
     mirror must never run)
  E  the candle reader failing → fail-open (returns None)

analysis/test_s1_anti_bounce.py — CEO 2026-12-04 (own-conclusions r2 re-spec).
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import trade_watchdog as tw
import hermes_constants as hc

LO = 50000.0
HI = 50400.0
LOGS = []


def _order(direction, trigger, oid="t-s1"):
    return {"id": oid, "coin": "BTC", "direction": direction,
            "trigger_price": trigger, "note": ""}


def main():
    _orig_log, _orig_ext = tw.log, tw._sixty_min_extreme
    _orig_enf, _orig_log_sw = hc.S1_ENFORCED, hc.S1_SHADOW_LOG
    tw.log = lambda *a, **k: LOGS.append(a[0] if a else "")
    tw._sixty_min_extreme = lambda token: (LO, HI)
    try:
        # A — shadow: 0.70% off the low, would-block, but exec proceeds
        hc.S1_ENFORCED = False
        r = tw._s1_gate(_order("short", 50350))
        assert r is None, f"A: shadow must never block, got {r}"
        assert any("WOULD-BLOCK" in m and "shadow" in m for m in LOGS), f"A: no shadow log: {LOGS}"

        # B — enforced: same order now defers
        LOGS.clear()
        hc.S1_ENFORCED = True
        r = tw._s1_gate(_order("short", 50350))
        assert isinstance(r, dict) and "s1 defer" in r.get("hl_result", ""), f"B: no defer: {r}"
        assert r["auto_executed"] is False, r
        assert any("DEFER (enforced)" in m for m in LOGS), f"B: no enforced log: {LOGS}"

        # C — enforced: 0.04% off the low passes through
        LOGS.clear()
        r = tw._s1_gate(_order("short", 50020))
        assert r is None, f"C: a near-the-low short must pass, got {r}"
        assert any("pass" in m for m in LOGS), f"C: no pass log: {LOGS}"

        # D — enforced: LONG never reaches the gate (mirror is banned)
        LOGS.clear()
        r = tw._s1_gate(_order("long", 50350))
        assert r is None, f"D: long blocked: {r}"
        assert not any(m.startswith("S1") for m in LOGS), f"D: long logged: {LOGS}"

        # E — the candle reader blows up → fail-open (proceed + warn)
        LOGS.clear()
        def _boom(token):
            raise RuntimeError("reader down")
        tw._sixty_min_extreme = _boom
        r = tw._s1_gate(_order("short", 50350))
        assert r is None, f"E: must fail-open, got {r}"
        assert any("non-blocking" in m for m in LOGS), f"E: no warn: {LOGS}"

        print("S1 anti-bounce: PASS — shadow logs/blocks nothing; "
              "enforced defers the bounce-chase, passes the near-low, "
              "never touches LONG, fails open")
    finally:
        tw.log, tw._sixty_min_extreme = _orig_log, _orig_ext
        hc.S1_ENFORCED, hc.S1_SHADOW_LOG = _orig_enf, _orig_log_sw


if __name__ == "__main__":
    main()
