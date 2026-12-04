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
  F  MONITOR PLACEMENT (bug_hunter): an enforced defer must be
     absorbed BEFORE the monitor's one-shot 'triggered' burn — a
     deferred rung keeps its pre-trigger state and retries next cycle
     (a gate in the exec path runs AFTER that burn: the rung is
     orphaned, never retried); control: shadow still steers + burns
     'triggered' exactly as before.

analysis/test_s1_anti_bounce.py — CEO 2026-12-04 (own-conclusions r2 re-spec).
"""
import json, os, sys, tempfile, time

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

        # F — monitor placement: the enforce defer must happen BEFORE
        # the monitor's one-shot 'triggered' burn (the burn is terminal:
        # the monitor skips 'triggered' forever + 15-min orphan alert).
        hd = tempfile.mkdtemp(prefix="s1mon-")
        cfg_p, st_p = os.path.join(hd, "pending_orders.json"), \
            os.path.join(hd, "pending_orders_state.json")
        json.dump({"orders": [{"id": "t-mon", "coin": "BTC",
                               "direction": "short", "trigger": "below",
                               "trigger_price": 49900, "amount_usdt": 11.1,
                               "leverage": 5, "sl": 51000, "target": 49000,
                               "confidence": 60, "note": ""}]}, open(cfg_p, "w"))
        json.dump({"t-mon": {"status": "retested", "ts": time.time(),
                              "price": 49900}}, open(st_p, "w"))
        _o = (tw.PENDING_ORDERS_CONFIG, tw.PENDING_ORDERS_STATE,
              tw.HERMES_DATA, tw.PENDING_ORDERS_CAN_PERSIST,
              tw._momentum_confirm, tw._sixty_min_extreme)
        tw.PENDING_ORDERS_CONFIG, tw.PENDING_ORDERS_STATE = cfg_p, st_p
        tw.HERMES_DATA = hd
        tw.PENDING_ORDERS_CAN_PERSIST = True
        tw._momentum_confirm = lambda *a, **k: True   # reach the fill funnel
        # 49900 vs 60-min low 49000 = 1.84% retrace → qualifies
        tw._sixty_min_extreme = lambda token: (49000.0, 50500.0)
        try:
            LOGS.clear()
            hc.S1_ENFORCED = True
            steers = tw._monitor_pending_orders_impl(49850)
            assert not any(s.get("category") == "pending_order"
                           for s in steers), f"F: deferred rung steered: {steers}"
            _st = json.load(open(st_p))
            assert _st["t-mon"]["status"] == "retested", \
                f"F: deferred rung state burned to " \
                f"{_st['t-mon']['status']!r} — it can never retry"
            assert any("DEFER (enforced)" in m for m in LOGS), f"F: no defer log: {LOGS}"

            # control — shadow: the same cross steers + burns 'triggered'
            # (proves the fixture really drives the fill funnel)
            LOGS.clear()
            hc.S1_ENFORCED = False
            steers = tw._monitor_pending_orders_impl(49850)
            assert any(s.get("category") == "pending_order"
                       for s in steers), "F(control): shadow cross did not steer"
            _st = json.load(open(st_p))
            assert _st["t-mon"]["status"] == "triggered", \
                f"F(control): no burn → fixture not driving the funnel: {_st}"
        finally:
            (tw.PENDING_ORDERS_CONFIG, tw.PENDING_ORDERS_STATE,
             tw.HERMES_DATA, tw.PENDING_ORDERS_CAN_PERSIST,
             tw._momentum_confirm, tw._sixty_min_extreme) = _o

        print("S1 anti-bounce: PASS — shadow logs/blocks nothing; "
              "enforced defers the bounce-chase, passes the near-low, "
              "never touches LONG, fails open; the defer lands before "
              "the one-shot burn (retries, never orphans)")
    finally:
        tw.log, tw._sixty_min_extreme = _orig_log, _orig_ext
        hc.S1_ENFORCED, hc.S1_SHADOW_LOG = _orig_enf, _orig_log_sw


if __name__ == "__main__":
    main()
