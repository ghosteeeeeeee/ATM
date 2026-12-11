#!/usr/bin/env python3
"""MEDIUM-TIER fill runnable check — drives the REAL _ladder_keeper.

CEO 2026-12-11: "there should always be at least 3 orders in each
direction (near, medium, far)". The 12-11 audit: longs had near=1,
medium=0, far=16 (the reach rule covers only the near; the far came
from the historical stack) while the shorts' medium band filled
organically off the down-legs. This check:

  A) the long side with near+far but NO medium → ONE medium derived at
     the 4h sh+60 (the band 2-10%), shaped like the near derives (the
     reclaim SL, the 3·ATR1h disaster TP, serial, retest);
  B) the short side with all three tiers → NO short derive;
  C) idempotent: a second cycle derives nothing new and does NOT
     re-level the medium (it is never the nearest rung);
  D) the 4h level outside the medium band → no derive (no structure,
     no arm — the F-2 class);
  E) the real config was never written (the patch-leak guard).

analysis/test_medium_tier_fill.py
"""
import json, os, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import paths
import auto_trader
import spike_state

REAL_HD = paths.HERMES_DATA
PRICE = 60000.0

# the long side: near (+1.5%), far (+11.7%), NO medium
LONGS = [
    {"id": "t-long-near", "coin": "BTC", "direction": "long",
     "trigger": "above", "trigger_price": 60900,      # +1.50% in-band
     "amount_usdt": 11.1, "leverage": 10, "sl": 60400, "target": 61800,
     "confidence": 60, "serial": True, "dynamic_sl": False},
    {"id": "t-long-far", "coin": "BTC", "direction": "long",
     "trigger": "above", "trigger_price": 67000,      # +11.67% far
     "amount_usdt": 11.1, "leverage": 10, "sl": 66400, "target": 68500,
     "confidence": 60, "serial": True, "dynamic_sl": False},
]
# the short side: all three tiers → the fill must stay inert
SHORTS = [
    {"id": "t-short-near", "coin": "BTC", "direction": "short",
     "trigger": "below", "trigger_price": 59100,      # −1.50%
     "amount_usdt": 11.1, "leverage": 10, "sl": 59600, "target": 58200,
     "confidence": 60, "serial": True, "dynamic_sl": False},
    {"id": "t-short-med", "coin": "BTC", "direction": "short",
     "trigger": "below", "trigger_price": 57500,      # −4.17%
     "amount_usdt": 11.1, "leverage": 10, "sl": 58000, "target": 56400,
     "confidence": 60, "serial": True, "dynamic_sl": False},
    {"id": "t-short-far", "coin": "BTC", "direction": "short",
     "trigger": "below", "trigger_price": 53000,      # −11.67%
     "amount_usdt": 11.1, "leverage": 10, "sl": 53600, "target": 51800,
     "confidence": 60, "serial": True, "dynamic_sl": False},
]
DECISION = {"price": PRICE, "structure_detail": {
    "15m": {"sh": 60500, "sl": 59500, "atr": 300},
    "1h":  {"sh": 61000, "sl": 59000, "atr": 3000},
    # the 4h sh at +5.0% → the medium long must derive at 63,060;
    # the 4h sl −6.3% (irrelevant — the shorts are covered)
    "4h":  {"sh": 63000, "sl": 56200, "atr": 9000}}}


def _run(decision):
    hd = tempfile.mkdtemp(prefix="medtier-")
    json.dump({"orders": [dict(o) for o in LONGS + SHORTS]},
              open(os.path.join(hd, "pending_orders.json"), "w"), indent=1)
    json.dump({}, open(os.path.join(hd, "pending_orders_state.json"), "w"))
    logs = []
    paths.HERMES_DATA = hd
    auto_trader.HERMES_DATA = hd
    auto_trader.DB.log_event = lambda lvl, msg: logs.append(msg)
    _orig = spike_state.spike_state
    spike_state.spike_state = lambda coin: (None, "test")
    try:
        auto_trader._ladder_keeper(dict(decision), {})
        cfg = json.load(open(os.path.join(hd, "pending_orders.json")))
        return {o["id"]: o for o in cfg["orders"]}, logs
    finally:
        paths.HERMES_DATA = REAL_HD
        auto_trader.HERMES_DATA = REAL_HD
        spike_state.spike_state = _orig


def main():
    real_cfg = os.path.join(REAL_HD, "pending_orders.json")
    before = os.stat(real_cfg)
    ok = 0

    # A) the medium long derives at the 4h sh+60 with the near shape
    rungs, logs = _run(DECISION)
    meds = [o for o in rungs.values()
            if o["id"].startswith("btc-auto-ladder-med-long")]
    assert len(meds) == 1, f"expected 1 medium long, got {len(meds)}"
    m = meds[0]
    assert m["trigger_price"] == 63060, m["trigger_price"]   # 63000+60
    assert m["trigger"] == "above" and m["direction"] == "long"
    assert m["sl"] == 62820, m["sl"]         # the reclaim: lv−0.6·ATR15
    assert m["target"] == 72060, m["target"]  # the disaster: +3·ATR1h
    assert m["serial"] is True and m["dynamic_sl"] is False
    assert m["entry_style"] == "retest"
    assert "MEDIUM-TIER" in m["note"] and "4h major level 63000" in m["note"]
    assert any("ladder_keeper_medium" in s for s in logs), logs
    print(f"A medium long: {m['trigger_price']} SL {m['sl']} TP {m['target']} ✓")
    ok += 1

    # B) no short derive (all three tiers covered)
    assert not [o for o in rungs.values()
                if o["id"].startswith("btc-auto-ladder-med-short")], \
        "the covered short side must not derive"
    n_short = len([o for o in rungs.values() if o["direction"] == "short"])
    assert n_short == 3, n_short
    print("B covered short side: inert ✓")
    ok += 1

    # C) idempotent: the second cycle adds nothing and never re-levels
    #    the medium (it is never the nearest rung — the near long is)
    before_ids = set(rungs)
    rungs2, _ = _run(DECISION)
    after_meds = [o for o in rungs2.values()
                  if o["id"].startswith("btc-auto-ladder-med-long")]
    assert len(after_meds) == 1 and after_meds[0]["trigger_price"] == 63060, \
        after_meds
    assert set(rungs2) - before_ids == set(), set(rungs2) - before_ids
    print("C idempotent: no duplicate, no re-level ✓")
    ok += 1

    # D) the 4h level outside the medium band → no derive
    d2 = json.loads(json.dumps(DECISION))
    d2["structure_detail"]["4h"]["sh"] = 61000    # +1.67% = near band
    rungs3, _ = _run(d2)
    assert not [o for o in rungs3.values()
                if o["id"].startswith("btc-auto-ladder-med")], rungs3
    d3 = json.loads(json.dumps(DECISION))
    d3["structure_detail"].pop("4h")              # no structure → no arm
    rungs4, _ = _run(d3)
    assert not [o for o in rungs4.values()
                if o["id"].startswith("btc-auto-ladder-med")], rungs4
    print("D out-of-band / missing-4h: no arm ✓")
    ok += 1

    # F) the boundary case (the live 12-11 find): the NEAR long drifts
    #    past 2% as the price slips (+2.04%) — it is still the near
    #    claimant and must NOT masquerade as the medium coverage
    d4 = json.loads(json.dumps(DECISION))
    d4["price"] = 46887.0                      # the live price that day
    d4["structure_detail"]["4h"]["sh"] = 48824  # the live 4h ceiling
    longs = [dict(o) for o in LONGS]
    longs[0]["trigger_price"] = round(46887.0 * 1.0204)   # 47843 = +2.04%
    _run_src = json.dumps({"orders": longs + SHORTS})
    import tempfile as _tf, json as _json
    hd = _tf.mkdtemp(prefix="medtier-f-")
    _json.dump(_json.loads(_run_src), open(os.path.join(hd, "pending_orders.json"), "w"))
    _json.dump({}, open(os.path.join(hd, "pending_orders_state.json"), "w"))
    paths.HERMES_DATA = hd; auto_trader.HERMES_DATA = hd
    auto_trader.DB.log_event = lambda lvl, msg: None
    _orig = spike_state.spike_state
    spike_state.spike_state = lambda coin: (None, "test")
    try:
        auto_trader._ladder_keeper(dict(d4), {})
        cfg = _json.load(open(os.path.join(hd, "pending_orders.json")))
    finally:
        paths.HERMES_DATA = REAL_HD; auto_trader.HERMES_DATA = REAL_HD
        spike_state.spike_state = _orig
    meds_f = [o for o in cfg["orders"] if o["id"].startswith("btc-auto-ladder-med-long")]
    assert len(meds_f) == 1, f"the drifted near must not count as medium: {meds_f}"
    assert meds_f[0]["trigger_price"] == 48884, meds_f[0]["trigger_price"]
    print(f"F drifted-near boundary: the medium still derives at {meds_f[0]['trigger_price']} ✓")
    ok += 1

    # E) the real config untouched (the patch-leak guard)
    after = os.stat(real_cfg)
    assert (before.st_mtime, before.st_size) == (after.st_mtime, after.st_size), \
        "the REAL pending_orders.json was written by the test!"
    print("E real config untouched ✓")
    ok += 1

    print(f"MEDIUM-TIER FILL: ALL PASS ({ok}/6)")


if __name__ == "__main__":
    main()
