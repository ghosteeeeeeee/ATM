#!/usr/bin/env python3
"""B1 leg-freeze runnable check — drives the REAL _ladder_keeper.

Run A (spike active):  the §17 re-level must be skipped on BOTH sides
(anchors kept) and the B1 log emitted.
Run B (no spike, control): the re-level MUST fire — proves the freeze,
not a dead pre-pass, is what blocked run A.
Also asserts the real config was never written (a patch leak guard).

analysis/test_b1_leg_freeze.py — CEO 2026-12-04 "more of the #17227
class" (own-conclusions r1+r2 → B1).
"""
import json, os, re, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import paths
import auto_trader
import spike_state

REAL_HD = paths.HERMES_DATA
FIXTURE = {
    "t-short": {"id": "t-short", "coin": "BTC", "direction": "short",
                "trigger": "below", "trigger_price": 57000,   # 5% below price = out of band
                "amount_usdt": 11.1, "leverage": 10, "sl": 57500, "target": 56000,
                "confidence": 60, "serial": True, "dynamic_sl": False},
    "t-long":  {"id": "t-long", "coin": "BTC", "direction": "long",
                "trigger": "above", "trigger_price": 62400,   # 4% above price = out of band
                "amount_usdt": 11.1, "leverage": 10, "sl": 61900, "target": 63500,
                "confidence": 60, "serial": True, "dynamic_sl": False},
}
DECISION = {"price": 60000, "structure_detail": {
    "15m": {"sh": 60500, "sl": 59500, "atr": 300},
    "1h":  {"sh": 61000, "sl": 59000, "atr": 3000}}}   # 3*ATR reach = ±9000: both rungs ready → derive inert


def _run(spike):
    hd = tempfile.mkdtemp(prefix="b1freeze-")
    json.dump({"orders": [dict(o) for o in FIXTURE.values()]},
              open(os.path.join(hd, "pending_orders.json"), "w"), indent=1)
    json.dump({}, open(os.path.join(hd, "pending_orders_state.json"), "w"))
    logs = []
    paths.HERMES_DATA = hd
    auto_trader.HERMES_DATA = hd
    auto_trader.DB.log_event = lambda lvl, msg: logs.append(msg)
    _orig = spike_state.spike_state
    spike_state.spike_state = lambda coin: (spike, "test")
    try:
        auto_trader._ladder_keeper(dict(DECISION), {})
        cfg = json.load(open(os.path.join(hd, "pending_orders.json")))
        return {o["id"]: o for o in cfg["orders"]}, logs
    finally:
        paths.HERMES_DATA = REAL_HD
        auto_trader.HERMES_DATA = REAL_HD
        spike_state.spike_state = _orig


def main():
    real_cfg = os.path.join(REAL_HD, "pending_orders.json")
    before = os.stat(real_cfg)

    a_by, a_logs = _run("down")      # A: the leg is active → freeze
    b_by, b_logs = _run(None)        # B: control → no leg → re-level fires

    # A — during the leg both anchors must be untouched
    assert a_by["t-short"]["trigger_price"] == 57000, \
        f"A: short anchor moved during the leg → {a_by['t-short']['trigger_price']}"
    assert a_by["t-long"]["trigger_price"] == 62400, \
        f"A: long anchor moved during the leg → {a_by['t-long']['trigger_price']}"
    assert any("B1 leg-freeze" in m for m in a_logs), f"A: no B1 log; tail={a_logs[-3:]}"
    # the real re-level line reads "§17 re-level <side> <id> trigger ...";
    # the B1 line says "§17 re-level skipped for ..." — match only the former
    assert not any(re.search(r"§17 re-level (?:short|long) ", m) for m in a_logs), \
        "A: re-level ran despite the freeze"

    # B — control: without a leg the pre-pass must still work
    assert b_by["t-short"]["trigger_price"] != 57000, \
        "B(control): short re-level did NOT fire — the freeze assert would be vacuous"
    assert b_by["t-long"]["trigger_price"] != 62400, \
        f"B(control): long re-level did NOT fire → {b_by['t-long']['trigger_price']}"
    assert any("§17 re-level" in m for m in b_logs), "B: no re-level log"

    # C — revert path: BAND_FREEZE_ON_LEG=False with the SAME leg active
    # must behave exactly as before the feature (pre-pass still re-levels)
    import hermes_constants as _hc
    _orig_frz = _hc.BAND_FREEZE_ON_LEG
    _hc.BAND_FREEZE_ON_LEG = False
    try:
        c_by, c_logs = _run("down")
    finally:
        _hc.BAND_FREEZE_ON_LEG = _orig_frz
    assert c_by["t-short"]["trigger_price"] != 57000, \
        "C(revert): toggle OFF but the short re-level did not fire"
    assert c_by["t-long"]["trigger_price"] != 62400, \
        "C(revert): toggle OFF but the long re-level did not fire"
    assert any("§17 re-level" in m for m in c_logs), "C(revert): no re-level log"
    assert not any("B1 leg-freeze" in m for m in c_logs), \
        "C(revert): freeze still logged with the toggle OFF"

    after = os.stat(real_cfg)
    assert (before.st_mtime_ns, before.st_size) == (after.st_mtime_ns, after.st_size), \
        "the real config was written — a patch leaked"

    print("B1 leg-freeze: PASS — both anchors frozen during a leg; "
          "the control re-level still fires without one; the OFF "
          "toggle restores the pre-B1 behavior")


if __name__ == "__main__":
    main()
