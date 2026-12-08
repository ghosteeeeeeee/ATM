# Bug Hunter Verdict — ai-trader-chop (commit 30dff5ce)

**Auditor:** bug-hunter-chop (subagent) · **Date:** 2026-12-08T18:51Z
**Verdict: CHANGES-REQUESTED → 1 CRITICAL bug found and fixed (BUG-120), 1 calibration/design recommendation for the CEO (no thresholds touched), battery 8/8 PASS.**

---

## FINDING 1 — CRITICAL (BUG-120, FIXED): the signal NEVER ran in the pipeline

ISSUE: Both registry entries error on every FAST cycle — `ai-trader-chop` has emitted zero times because `evaluate()` was never reached in production, independent of any threshold.

SEVERITY: CRITICAL (the signal was 100% dead on arrival)

FILES:
- `scripts/signals/__init__.py:574-575` (registry entries `ai_trader_chop_long` / `ai_trader_chop_short`)
- `scripts/signals/__init__.py:694-725` (`_run_signal` — import-by-name resolution; FIXED)

ROOT CAUSE:
`run_all_signals` builds `work = [(signal['name'], signal['run'].__name__), ...]` and `_run_signal`
imports the module **from the registry entry NAME** (`__import__(sig_name)` → `__import__('signals.'+sig_name)`).
The chop entries are named `ai_trader_chop_long` / `ai_trader_chop_short`, but the module is
`signals/ai_trader_chop.py`. No module `signals.ai_trader_chop_long` exists → both imports raise
`ImportError` → `_run_signal` returns `ERROR: No module named 'signals.ai_trader_chop_long'` before
any of `_emit` / `_live_decision` / `evaluate` executes. Verified: this is the **only** mismatched
entry in the whole 91-entry registry (programmatic check: all other 89 names resolve to a module).

EVIDENCE (all commands run):
- `pipeline.log` grep: **52 ERROR lines** (`26 FAST cycles × 2 entries`), 2026-12-08 17:55:35 → 18:45:38:
  `Signal ai_trader_chop_long: ERROR → ERROR: No module named 'signals.ai_trader_chop_long'`
- Live repro before fix: `run_all_signals(chop entries)` → `{'ai_trader_chop_long': "ERROR: No module named 'signals.ai_trader_chop_long'", 'ai_trader_chop_short': ...}`
- Import repro: `__import__('ai_trader_chop_long')` → ImportError; `__import__('signals.ai_trader_chop_long')` → ImportError.
- Note: the "16-sample live diagnosis" in the module comments was evidently a **manual** replay
  (`python3 signals/ai_trader_chop.py` / `_live_decision` direct calls) — the runner path itself
  never executed the module. The "registry wiring verified live" claim in the audit brief was
  wrong: `get_registered_signals()` shows both entries (run is not None), but resolution happens
  in `_run_signal` at execution time, and there it fails.

FIX (applied, minimal, root cause):
Third fallback in `_run_signal` — only reached when **both** name-based imports fail (today: chop only):

```python
fn = None
try:
    mod = __import__(sig_name, fromlist=[fn_name])
except ImportError:
    try:
        mod = __import__(f'signals.{sig_name}', fromlist=[fn_name])
    except ImportError:
        # BUG-HUNTER 2026-12-08: registry name may differ from the module
        # (e.g. 'ai_trader_chop_long' lives in signals.ai_trader_chop) —
        # resolve the registered callable directly instead of erroring every cycle.
        mod = None
        fn = next((s['run'] for s in SIGNAL_REGISTRY
                   if s['name'] == sig_name and s.get('run') is not None), None)
        if fn is None:
            raise
if mod is not None:
    fn = getattr(mod, fn_name, None)
if fn is None:
    return sig_name, None
```
Other 89 entries take the first import branch exactly as before → zero behavior change.
(Alternative considered: renaming/splitting the module to satisfy name==module — rejected: two
registry names are needed for the per-direction flags, and a shared fallback in the runner is
smaller than 2 new files.)

VERIFICATION (all run, all green):
1. `run_all_signals` on the 2 chop entries → `{'ai_trader_chop_long': 0, 'ai_trader_chop_short': 0}` (was ERROR).
2. **Live pipeline**, fresh cycle after the fix: `18:47:49 Signal ai_trader_chop_long: 0`, `18:48:37 Signal ai_trader_chop_long: 0 / ai_trader_chop_short: 0`, `signals_runner [FAST]: 48 done, 0 errors` — previously `48 done, 2 errors` every cycle.
3. Regression: `hh_hl, engulfing, bb_bounce_v2_long, range_reversion_long, range_reversion_short, coiled_spring` through `run_all_signals` → all `0`, no errors (name-import path unchanged).
4. Battery (below) 8/8 PASS.
5. `signals_runner` runs as a fresh pipeline step every minute (STEPS_EVERY_MIN in run_pipeline.py, hermes-pipeline.timer) — no daemon restart needed; confirmed live above.

---

## FINDING 2 — CALIBRATION/DESIGN (no code change; CEO decision): the pure core still fires 0× in current regime

ISSUE: With the wiring fixed, a fresh-eyes replay of the pure `evaluate()` against live candles
shows the no-levels gate death is real and structural — behind "no-levels" there is **no
implementation bug** in candidate generation / below-res logic / bucket keys / eps-tol coherence;
the pincer is between two THRESHOLDS: `MAX_LEVEL_PCT=2.5` and full-24h retirement band `0.5×ATR15`.

SEVERITY: MEDIUM (blocks the signal's target regime; thresholds are CEO-owned — NOT changed)

FILES: `scripts/signals/ai_trader_chop.py:81-110` (`_established_levels`), `:46-63` (constants)

EVIDENCE — replay `/tmp/replay_chop.py` (replicates `_established_levels` + evaluate's gates
verbatim, inputs rebuilt per timestamp from live DB candles: 1m×1440, 5m/15m zigzag×300, atr15):

- **192 samples, 48h, every 15min: fired = 0.**
  `death: {no-levels: 183 (95%), box-formd-no-arrival: 9, fired: 0}`
  Within no-levels the dead side is **sup 143× / res 40×**.
- Per-sample candidate deaths: `retired-by-break` dominates `taps<2` by roughly 5-10×
  (e.g. ts=1796711700: sup 50 retired / 0 taps<2; ts=1796722500: sup 50 retired, res 13 retired vs 10 taps<2).
  The old TOUCH_TOL calibration already fixed the taps<2 limb — it is no longer the binding constraint.
- Drill at latest timestamp (commands run):
  `price=47577, atr15=366 (brk=183), 24h close range 46214–48130 (4.03%), candidates within 2.5% = 79`
  - Support survives only if `min_close ≥ L − brk` → `L ≤ 46397`, AND `L ≥ 0.975×price = 46387`
    → **survival band is 10 points wide** → 0 of 50 sup candidates survive (all `retired-by-break`).
  - Resistance: nearest survivor 47948 (max_close +... 48130 < 47948+183 → survived by **0.5 pts**).
  - Mechanics: retirement scans the **entire 24h window**, so in a ranging market every interior
    level that price ever closed 0.5×ATR beyond is permanently dead; the only survivors are
    within `brk` of the 24h extremes AND inside the ±2.5% radius of current price.
    Whenever price has bounced more than `2.5% + 0.5×ATR% ≈ 2.9%` off the 24h low, **no support
    can exist by construction**.
  - In the CEO's cited 41k–48k regime (17% wide): both box extremes are >2.5% from price →
    guaranteed no-levels — matches the recorded 10/16 "no-levels" samples.
- The 9 box-formed samples all died at "not arrived" (price >eps from both sides) — normal mid-box,
  arrival/bounce logic behaves correctly (see pairing check below).

BUG-vs-CALIBRATION VERDICT: **The silence was ~100% the wiring bug (CRITICAL, fixed). The recorded
"10/16 no-levels" statistic behind it is a genuine threshold conflict, NOT a code bug** — retirement
semantics match the docstring spec exactly ("a level retires when a 1m close passes it by >0.5×ATR15").
Strongest number: 52/52 pipeline cycles errored pre-fix; post-fix replay still 0/192 fires with
183/192 no-levels, of which ~90% of candidate deaths are retired-by-break (10-pt survival band at
the latest timestamp).

RECOMMENDATIONS (CEO decides; no thresholds changed):
1. Narrow retirement to *the level's own side of the current state* (retire only if price still
   sits beyond the level), or a shorter window (e.g. breaks since the level's last tap) — keeps
   "never ride breaks" while letting reclaimed mid-box levels breathe.
2. Scale `MAX_LEVEL_PCT` with the observed 24h range (e.g. `max(2.5, range_pct/2)`) or drop it to
   let the opposite side of a wide box qualify.
3. Re-run the 16-sample diagnosis after the wiring fix before further tuning — the old samples
   mixed this bug with threshold deaths.

---

## Checklist findings (no bug)

- **Pairing logic (item 1):** `hit = _arrived_rejected(sup,'LONG') or _arrived_rejected(res,'SHORT')`
  is correct: price near sup attempts LONG; if it refuses, SHORT's `dist = res − price ≈ box% > eps`
  refuses too — never falls to the wrong side. Proven by test A/G/G2 and by the replay's gate logs
  (`LONG: not arrived (2.266% > eps 0.231%)` / `SHORT: not arrived ...` pairs, no cross-side leaks).
  Bucket collisions (bucket = 0.05% of price ≈ 24 pts at 47.5k) merge only sub-tolerance twins;
  round grid is shadowed by a swing ≤24 pts away — tap difference is well inside tol=48 pts. Not a bug.
- **Zone guard (item 2):** `_armed_rungs()` structure verified against live files —
  `pending_orders.json` = `{'orders': [...]}`, `pending_orders_state.json` = `{id: {'status': ...}}`
  (dict, so `.get()` works; a list would have raised → []). Live status vocabulary:
  `fired:85, error:14, retested:4, first_break:1` — `first_break`/`retested` **correctly count as
  armed** (not in the exclusion tuple), orders with **no state entry count as armed** (fail-closed).
  Live call returns 25 rungs, no exception. `except → []` is fail-OPEN: a read failure silently
  disables the zone claim — acceptable LOW risk (brain's one-position-per-token dup gate still
  blocks a second BTC position), but a log line on failure would be better.
- **Registry/flags/shadow/cooldown (item 3):** entries resolve (post-fix, live `0` results);
  flags read via `getattr(hc, 'AI_TRADER_CHOP_PLUS/MINUS_ENABLED')` — verified True/True/False live;
  SHADOW returns 1 **before** `add_signal` (ai_trader_chop.py:240-241) and `set_cooldown` sits after
  `if sid` inside the LIVE branch (line 247-248) → shadow sets no cooldown. `[LIVE]/[SHADOW]` log
  present. Not forced live (would write a real signal; SHADOW flag is CEO-owned) — verified by
  code path read, not execution.
- **Exception containment (item 4):** `_run_signal` wraps everything in `try/except → ERROR string`;
  `run_all_signals` additionally wraps `future.result()`. sqlite/spike_state raising inside chop
  cannot kill the cycle — live proof: 26 cycles with 2 ERRORs each still logged
  `48 done, 2 errors` and kept running the other 46 signals.
- **Spec fidelity (item 7):** BTC-only (`TOKEN='BTC'`, both entries), no `pending_orders` WRITES
  (only `json.load` reads), spike-gate first in `evaluate`, retirement-on-break in
  `_established_levels`, TP = opposite level, `MIN_TP_PCT=0.4` enforced, `≥2 taps` enforced,
  cooldown/recent-trade/open-position guards all present. Minor: unused `import time` at module
  top (trivial, left alone); docstring's "trailing stop" is executor-side, not this module's.

---

## Tag tracking (item 5): will trades land as `ai-trader-chop%`?

**Yes, with two caveats — and one downstream gate the CEO should know about.**

- `add_signal(signal_type='ai-trader-chop+', source='ai-trader-chop+')`: the `'+'` is NOT special-cased.
  Not in `_DEAD_SIGNALS`, not in `SIGNAL_SOURCE_BLACKLIST` (verified programmatically: both
  `ai-trader-chop+` and `ai-trader-chop` = False), `_BARE_TO_DIRECTIONAL` doesn't touch it
  (already directional), source blacklist component-split doesn't match anything.
- Execution chain verified: signals row INSERT stores `signal_type='ai-trader-chop+'` (merge UPDATE
  never touches `signal_type`) → compactor hotset passes `'signal_type'` → decider
  `execute_trade(signal_type=sig.get('signal_type',''))` → `_signal_for_trade = signal_type or source`
  (decider_run.py:3410) → `brain.py trade add --signal 'ai-trader-chop+'` → `trades.signal =
  'ai-trader-chop+'` → **`signal LIKE 'ai-trader-chop%'` MATCHES** ✓ (same convention as
  `ai-trader-auto%` in auto_trader.py:183).
- **Caveat 1 (systemic, all signals):** if another signal creates the token+direction row first in
  the 5-min merge window, `signal_type` stays the first writer's type — the trade then lands under
  the other tag with chop only in `source`/`signal_types`. Chop-cohort completeness ≈ chop-first
  rate. Pre-existing design, not chop-specific.
- **Caveat 2 (gate, likely binding):** `CONFLUENCE_REQUIRED = True` and `ai-trader-chop` is NOT in
  `STANDALONE_BYPASS_SIGNALS` → a solo chop signal (1 unique type) is BLOCKED at the compactor's
  confluence gate (`only 1 unique types — need 2+`). Trades can only open when a second source
  merges or the CEO adds `ai-trader-chop` to the bypass list. Recommend the CEO decide **before**
  expecting cohort data — without it the wiring fix gets you to "signal runs" but still
  "0 trades" (the linreg-fade precedent: 0/57 approvals until added to the bypass).

---

## Test battery (all run, post-fix)

```
analysis/test_ai_trader_chop.py          exit=0  ai-trader-chop: PASS — fires only on confirmed
                                        rejections at established levels; wick-in, break-retire,
                                        spike, zone-claim and thin-box all refuse
analysis/test_b1_leg_freeze.py           exit=0  B1 leg-freeze: PASS
analysis/test_b3_fill_context.py         exit=0  B3 fill-context: PASS
analysis/test_s1_anti_bounce.py          exit=0  S1 anti-bounce: PASS
analysis/test_pending_machine.py         exit=0  ALL PENDING-MACHINE TESTS PASS
analysis/test_rip_climax.py              exit=0  RIP-CLIMAX GATES: ALL PASS (7/7)
analysis/test_spike_state.py             exit=0  MTF SPIKE STATE: ALL PASS (8/8)
analysis/test_manual_exit_manager.py     exit=0  20 passed, 0 failed
```
8/8 PASS (run both before and after the fix — identical).

---

## UNCERTAINTIES

- Assumptions: `run_all_signals` is the only `_run_signal` caller (grepped scripts/ + analysis/;
  graphify cache noise aside, only `signals/__init__.py` references it). `signals_runner` gets a
  fresh interpreter every minute (evidenced by live cycles picking up the fix without restart).
- Not verified by execution (stated honestly): an actual LIVE emit through `add_signal`/brain
  (would create a real signal/trade; flags are CEO-owned — no forced fire). The `[LIVE]/[SHADOW]`
  log + cooldown-on-real-emit-only paths are verified by code read only.
- Replay caveat: `_established_levels` diagnosis in `/tmp/replay_chop.py` is a re-implementation
  with reasons; its sup/res outputs were cross-checked against `M._established_levels` at the drill
  timestamp (sup=None, res=47948.07 — identical).
- Confluence-gate claim for solo chop is from reading `signal_compactor.py` gate code, not from a
  chop signal reaching the compactor (none has yet — pre-fix it never emitted).
- `_armed_rungs` fail-open on read error: judged LOW because brain's dup gate is a second barrier;
  if T wants strict zone claims, log-and-fail-closed would be a 2-line change.

**Files changed:** `scripts/signals/__init__.py` (fix), `automation/bugs.json` (BUG-120),
this verdict. Commit: `bug-hunter: ai-trader-chop registry name/module mismatch — signal never ran (BUG-120)`.
