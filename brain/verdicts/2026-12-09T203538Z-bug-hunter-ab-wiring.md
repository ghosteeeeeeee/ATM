# Bug Hunter verdict — A/B `rung_fill_governor` wiring

**Auditor:** bug-hunter-ab-wiring (subagent of lead) · **Date:** 2026-12-09T20:35Z
**Scope:** commits `9e008bfa` (gate param indirection + arm stamp), `8c556198` (`--experiment` + round-trip test), `4257a049` (spec §7), the runtime registry `config/ab_tests.json`, and the full chain monitor → steer payload → `brain.py trade add` → `position_manager` close → `ab_results`.
**Method:** every claim below was executed (grep/read + running code); nothing is asserted from the notes.

## Headline

**CHANGES-REQUESTED** on the gate indirection and on the stamp chain (2 CRITICAL/HIGH defects — the whole A/B was inert in production), **PASS** on the registry, **CHANGES-REQUESTED** on the tests (the round-trip test could not see either defect). 5 real bugs found and fixed in this pass (commit `749fe373`), 2 design/doc mismatches left OPEN for a ruling.

| Area | Verdict | Why |
|---|---|---|
| Gate indirection (arm draw + params) | **CHANGES-REQUESTED → fixed** | BUG-121 CRITICAL: the draw call TypeError'd on every cycle and was swallowed → no arm, control params only, no stamp. BUG-125 LOW: the param `int()` sat outside the fail-open. |
| Stamp chain (`_ab_arm` → cmd → DB → `ab_results`) | **CHANGES-REQUESTED → fixed** | BUG-122 HIGH: the rebuilt steer payload dropped `_ab_arm`, so **no production fill was ever stamped**. brain/position_manager halves were verified correct. |
| Registry `config/ab_tests.json` | **PASS** (2 doc findings OPEN) | Schema matches both readers; enabling the top-level flag changes no other test; BUG-127 (no spawn branch) + BUG-126 (escape scope) are design/doc, not wiring. |
| Tests | **CHANGES-REQUESTED → fixed** | The round-trip test set `_ab_arm` by hand and stubbed the draw → it could not see BUG-121 or BUG-122; the monitor gate line was untested. Now covered (test_pending_machine groups 12/13). |
| z-cool-off state write | **CHANGES-REQUESTED → fixed** | BUG-123 HIGH (refresh every defer → the bound was unreachable) + BUG-124 MEDIUM (status writes stole the clock). |

## Battery (run by this auditor, after the fixes)

```
[0] analysis/test_rip_climax.py          :: RIP-CLIMAX GATES: ALL PASS (12/12)
[0] analysis/test_rung_governor_stamp.py :: governor stamp round-trip: PASS — the cmd carries
                                            --experiment rung_fill_governor:v_test_arm +
                                            the _exp_metadata stamp; the state lands fired
[0] analysis/test_b1_leg_freeze.py       :: B1 leg-freeze: PASS — both anchors frozen during a leg;
                                            the control re-level still fires without one; the OFF
                                            toggle restores the pre-B1 behavior
[0] analysis/test_b3_fill_context.py     :: B3 fill-context: PASS — {"fc_relevels": 2, ...}
[0] analysis/test_s1_anti_bounce.py      :: S1 anti-bounce: PASS — shadow logs/blocks nothing; ...
[0] analysis/test_pending_machine.py     :: ALL PENDING-MACHINE TESTS PASS   (now 13 groups incl.
                                            12 A/B arm draw+payload, 13 z-cool-off clock)
[0] analysis/test_spike_state.py         :: MTF SPIKE STATE: ALL PASS (8/8)
[0] analysis/test_manual_exit_manager.py :: 20 passed, 0 failed
```
All 8 green, exit 0 each. Also green before the fixes (so the failures were not test-breakage).

Extra evidence run for this audit:
- **Control byte-identity:** differential harness `git 9e008bfa^` vs working tree, fixtures 1–7 + a 12-point price sweep each + the revert case + fail-open = **77 comparisons, 0 mismatches** — `old(coin, price)`, `new(coin, price)` and `new(coin, price, params=v0_control)` return identical `(defer, reason)` tuples (byte-identical reasons too). Re-run after the fixes: still 77/0.
- **The broken call, reproduced:** `hermes_ab_utils.get_cached_ab_variant('rung_fill_governor', 'long')` → `TypeError: get_cached_ab_variant() missing 1 required positional argument: 'test_name'`.
- **The registry draw, executed:** `get_ab_variant('rung_fill_governor', 'long')` → `v3_takeoff` with `params {creek_mode: collapse_only, escape_bypass: True, z_cooloff_min: 30, cont_escape: True, stuck_timeout_h: 6}` in 113 ms, no W&B side effect.
- **Spawn branch, executed:** `ab_optimizer._spawn_new_variant('rung_fill_governor', [...])` → `None`.
- **Live state clean:** `data/pending_orders_state.json` = 109 entries, **no** `btc-auto-ladder-stamp-test` key, **no** `z_defer_ts` residue (checked before and after the battery); `grep -r btc-auto-ladder-stamp-test data/ config/` → no match.
- **W&B offline runs:** 3 run dirs total under `/root/.hermes/wandb/` (`offline-run-20260416_033248`, `offline-run-20260416_033405`, `offline-run-20261209_195147`), 128 K total; the battery created **none**.

---

## Finding 1 — BUG-121 · CRITICAL · FIXED (`749fe373`)

```
ISSUE: The gate site called get_cached_ab_variant with get_ab_variant's 2-arg
       shape → TypeError swallowed every cycle → no arm was ever drawn.
SEVERITY: CRITICAL
FILES: scripts/trade_watchdog.py:2107-2114 (gate site), scripts/hermes_ab_utils.py:167
```

**ROOT CAUSE:** `hermes_ab_utils.get_cached_ab_variant(token, direction, test_name)` takes **three** required args (its other two callers, `hl-sync-guardian.py:1628/1718`, pass three). The gate site called `_gav('rung_fill_governor', direction)` — the shape of `get_ab_variant(test_name, direction)`. The resulting `TypeError: missing 1 required positional argument: 'test_name'` was eaten by the bare `except Exception: _gv, _gp = {}, {}`, so on **every** cycle: `_gp = {}` (control params — proximity, no bypass, cool-off 0) and `_gv.get("id")` falsy → `order["_ab_arm"]` never set → no stamp. The whole experiment measured nothing while looking shipped.

**EVIDENCE:** executed the exact call → TypeError (above). The spec §7 recorded the same wrong function name, which is how it shipped.

**FIX:** import `get_ab_variant` (the call shape already matches it), and log the failure instead of swallowing it (`A/B arm draw failed (...) — control params (no arm stamp)`). Spec §7 corrected to name `get_ab_variant`.

**VERIFICATION:** `analysis/test_pending_machine.py` group 12 now drives the **real** monitor gate site and asserts the drawn arm is one of the registry's enabled ids — it fails on the pre-fix code. Group 12/13 pass; the logs show real arms (`[arm v1_collapse_only]`, `[arm v2_escape_bypass]`).

**UNCERTAINTIES:** chose `get_ab_variant` (no cache, no W&B) over `get_cached_ab_variant(coin, direction, 'rung_fill_governor')` because `pending_order_monitor` is a **fresh process every minute** (`run_pipeline.py` STEEPS_EVERY_MIN via `subprocess.Popen`) — the cache and the `_wandb_run` handle are process-local, so the cached variant would have spun **one W&B offline run per cycle while a rung was at the gate site** (up to 1440/day; today's count is 3 dirs) plus `wandb.init` latency on the fill path. If per-cycle assignment telemetry is wanted, put it in `record_ab_outcome` (already logs on close), not on the draw.

---

## Finding 2 — BUG-122 · HIGH · FIXED (`749fe373`)

```
ISSUE: The rebuilt steer payload dropped _ab_arm — the exec never saw the arm,
       so no production fill ever carried --experiment / --exp-metadata-json.
SEVERITY: HIGH
FILES: scripts/trade_watchdog.py:2338-2364 (payload rebuild), :3189 and
       scripts/pending_order_monitor.py:53 (both exec callers)
```

**ROOT CAUSE:** the monitor sets `order["_ab_arm"]` on the **config** dict (`trade_watchdog.py:2136`), but the steer it emits is a **rebuilt** dict with an explicit key list (`id, coin, direction, trigger_price, amount_usdt, leverage, sl, target, confidence, note, dynamic_sl, prearmed_add, band_exempt, skip_be_lock, giveback_pct, min_lock_pct`). Both production exec callers pass `action["order"]` — the rebuilt payload. `_ab_arm` was not in the list → it died at the rebuild. This is exactly the "F2 dropped-key" class the adjacent comments warn about (`dynamic_sl` was added for the same reason).

**EVIDENCE:** `grep -rn _ab_arm --include=*.py` → only three hits: the set site (2136), the exec read (2637/2640/2642), and the test (which sets it by hand). Both call sites of `_execute_pending_order` pass `action["order"]`.

**FIX:** `"_ab_arm": order.get("_ab_arm")` added to the rebuilt payload (None when absent → the exec's `if order.get("_ab_arm")` stays falsy → no flags for unstamped fills).

**VERIFICATION:** group 12 asserts the **emitted steer** carries `_ab_arm` ∈ registry ids; battery green.

**UNCERTAINTIES:** none — the payload is the only carrier; no other path passes the config dict to the exec.

---

## Finding 3 — BUG-123 · HIGH · FIXED (`749fe373`)

```
ISSUE: The z-cool-off clock was rewritten on every z-defer, so z_cooloff_min
       could never expire — the v2/v3 bound was dead and the starvation stood.
SEVERITY: HIGH
FILES: scripts/trade_watchdog.py:2160-2171 (gate site z write)
```

**ROOT CAUSE:** `state[oid] = {**prev, "z_defer_ts": time.time()}` ran on **every** z-tier defer. A crossed rung reaches the gate site every cycle while the tier holds → the stamp was refreshed every cycle → `z_elapsed_min ≈ 60 s` forever → `z_elapsed_min >= 30` never true. The unit test (case 12) fed `z_elapsed_min` **directly** into the function, so it passed while the integration wiring made the value unreachable — a textbook stubbed-out-the-line-under-test.

**EVIDENCE:** code path above; the state file had zero `z_defer_ts` entries in production because the arm draw was also broken (Finding 1) — the two defects masked each other.

**FIX:** stamp only when absent (first z-defer = the cool-off origin). Control (`z_cooloff_min=0`) is unaffected: `_z_cool` falsy → `(c)` always trips regardless of elapsed.

**VERIFICATION:** group 13 drives two consecutive z-defers and asserts the ts is byte-identical; then a reclaim transition and a re-cross, both asserting the same ts. Battery green; the 77/0 differential re-run confirms no control-path change.

**UNCERTAINTIES:** none on the mechanism. Whether "cool-off from the first defer" is the CEO's intent vs "from the last" is an intent question — but "from the last" is unbounded by construction, so it cannot be what "the z-wait is bounded" means.

---

## Finding 4 — BUG-124 · MEDIUM · FIXED (`749fe373`)

```
ISSUE: Full-replacement status writes dropped z_defer_ts — a rung transition
       stole the cool-off clock (bounded-delay → possible repeated starvation).
SEVERITY: MEDIUM
FILES: scripts/trade_watchdog.py:1955, :1965, :2077, :2101 (the four writers)
```

**ROOT CAUSE:** `state[oid] = {"status": ..., "ts": ..., "price": ...}` replaces the whole entry. Four monitor sites do this (rejected→retested reclaim, first_break→retested reclaim, and the two first_break writes). With Finding 3 fixed, a choppy spike that oscillates around the trigger alternates gate-site cycles with reclaim/first_break cycles → the key is dropped → the clock restarts → `z_cooloff_min` may never complete while the tier holds.

**EVIDENCE:** the four writers (grep + reads); the reclaim path is reached whenever price moves back above/below the trigger between defers — routine in exactly the spike context (z-tier STRONG) this arm targets.

**FIX:** new `_status_entry(oid, state, **entry)` helper carries **only** `z_defer_ts` into a full-replacement write (every other key still intentionally dropped — one-shot semantics unchanged). All four sites converted; the terminal writes (`triggered`, `fired`/`error`, exec's `error`) intentionally do **not** carry it (the rung is consumed; the clock is moot).

**VERIFICATION:** helper unit check (carries / no-carry / empty-state); group 13's reclaim + re-cross steps; battery green.

**UNCERTAINTIES:** `auto_trader.py` only **reads** `pending_orders_state.json` (grep: read at :303/:926, no write), so no other writer can clobber the key.

---

## Finding 5 — BUG-125 · LOW · FIXED (`749fe373`)

```
ISSUE: int(params["z_cooloff_min"]) ran outside every try — a malformed
       registry value raised out of the gate and skipped that rung every cycle.
SEVERITY: LOW
FILES: scripts/trade_watchdog.py:1519-1527
```

**ROOT CAUSE:** the new param parsing sits between the constants `try/except` and the DB `try/except`, in no `try` of its own. `params={'z_cooloff_min': 'soon'}` → `ValueError` → the per-order isolation logs one WARN and skips the order — **permanently, every cycle** (silent starvation, the exact class this work targets). The registry is hand-edited config (`config/ab_tests.json.bak-20261209` proves it gets edited).

**EVIDENCE:** executed before the fix → `RAISED ValueError: invalid literal for int() with base 10: 'soon'`; after → `(False, '')`.

**FIX:** `try/except (TypeError, ValueError)` → fall back to `0` (control). `creek_mode` is `str()`-coerced and cannot raise; `escape_bypass_ok` is a `bool()` at the call site.

**VERIFICATION:** differential harness re-run prints normal returns for all four malformed shapes.

---

## Finding 6 — BUG-126 · MEDIUM · OPEN (needs a ruling, deliberately not changed)

```
ISSUE: Spec §7 says the escape bypass covers (b)+(z); the code bypasses ALL
       THREE trips, including (a) the RSI divergence (the 64,603 guard).
SEVERITY: MEDIUM (spec/behavior mismatch on a CEO-formalized guard)
FILES: scripts/trade_watchdog.py:1522-1525 vs brain/2026-12-09_rung-fill-sovereignty-spec.md §7
```

**Is it a real behavior difference? YES — AGREE with the task's premise: the spec's wording does not describe the code.**

Reachability of (a) under an escape, both directions:

- **Numeric construction (both conditions simultaneously):** trigger = 100, current price = 100.6 (≥ 0.5 % past the trigger → escape qualifies), window high `px_hi` = 100.9. Band: `100.9 × 0.995 = 100.3955 ≤ 100.6 < 100.9` ✓ **and** escape ✓. The band is relative to the **window high**, the escape to the **trigger** — 0.5 % of one does not bound the other, so there is no arithmetic reason the two are mutually exclusive. `_collapse` (RSI topped ≥ `RIP_RSI_TOP` then fell below `RIP_RSI_BELOW`) is a function of the RSI series only and holds independently of price.
- **State-machine reachability:** `_escaped` is set only in the `first_break` branch, and the escape path never writes state (it only reassigns the local `_ps`), so the status **stays `first_break`** and the escape re-qualifies **every** cycle while price remains ≥ 0.5 % past the trigger — the flag is not a one-cycle fluke.
- **Empirical:** the (a) fixture (`_rally_then_top()` at its last close) returns `(True, 'RSI divergence: the 1m RSI topped 100 (>= 90) and collapsed to 58 (< 75) while the price 177 holds below the window high 178')` with defaults and `(False, '')` with `escape_bypass_ok=True`.
- **Direction that would make it vacuous:** if `_escaped` had meant "price is *currently* ≥ 0.5 % past the trigger **and** at a fresh high", then `price ≥ px_hi` would make the band false. It does not mean that — it is a per-cycle distance test against the trigger, and `px_hi` is the max of the last 180 **closed** 1m closes (a pulled-back price sits below it). So the difference is real, not theoretical.

**VERDICT:** the code is broader than the spec. The code's own comment argues for the broad reading ("the takeoff fill must not be gated by the climax context"); the spec (written 6 minutes later, the CEO-facing contract) says "(b)+(z)" twice. **Recommendation: narrow the bypass to (b)+(z) unless T rules otherwise** — (a) is the CEO's formalized 64,603 guard and the spec is the contract; the fix is to move the early return from the top of the function to the (b) and (c) branches (test 11 still passes under narrowing: its fixture is a fresh rip, `_collapse` false and `price == peak`, so only (c) can trip). **Not changed here:** it is an intent ambiguity, not an obvious defect, and the CEO's takeoff thesis is the deciding input.

---

## Finding 7 — BUG-127 · LOW · OPEN (spec claim vs engine reality)

```
ISSUE: Spec §7 says the evolution "prunes and spawns over time"; the engine
       has no spawn branch for rung_fill_governor and returns None.
SEVERITY: LOW (spec accuracy)
FILES: scripts/ab_optimizer.py:273-446 vs spec §7
```

**EVIDENCE (executed):** `ab_optimizer._spawn_new_variant('rung_fill_governor', [...])` → `None` (the function only knows `sl-distance-test`, `entry-timing-test`, `trailing-stop-test`, `flip-trade-strategy`, then `return None` at :446). What **does** work for this test: the per-test `enabled` gate (`run_evolution:509`), the kill logic (PnL < −15 % primary, WR < 5 % + negative secondary, `MIN_TRADES_EVOLVE = 15`), promotion, weight normalization to 90, and `save_config` rewriting `config/ab_tests.json`.

**FIX OPTIONS:** add a `rung_fill_governor` spawn branch mutating `creek_mode` / `escape_bypass` / `z_cooloff_min`, or amend the spec to "prunes only". Not changed — a design decision, not a wiring defect.

---

## Checklist answers (what the parent asked, item by item)

**1. Control byte-identity — PASS.** 77/0 differential (pre-change `9e008bfa^` vs working tree; fixtures 1–7 + price sweeps + revert + fail-open), byte-identical reasons. The `_collapse` hoist is semantically identical to `(rmax >= top and rnow < below and <band>)` — same truth table, same short-circuit, same strings. **`_collapse` is always bound when (b) reads it:** the only statements between its definition (`:1573`) and (b) (`:1606`) are the (a) check and the ATR arithmetic; every early return (`len(closes) < 60 or len(h1) < 5`, `len(g) < p`, the constants/DB fail-opens) happens **above** the definition, so no path reaches (b) with it unbound — no NameError, no swallowed fail-open. (c) does not read it.

**2. Escape-bypass scope — AGREE it is a real difference.** Full evidence in Finding 6. Not changed; needs a ruling.

**3. z-cool-off state write — three sub-answers.** (a) the write is a **merge** (`{**(state.get(oid) or {}), "z_defer_ts": ...}`) so `status`/`price`/`ts` survive ✓ (was already correct). (b) **yes**, the four full-replacement transitions dropped the key and reset the clock (Finding 4), and — more importantly — the stamp was rewritten **every defer**, so the clock never advanced at all (Finding 3): the cool-off was unreachable and the starvation it was meant to bound was permanent. Both fixed. (c) `changed = True` is in scope (function-level `changed` assigned at `:1771`, `try` blocks do not create scope) and the state file **is** written after the loop: `if changed: atomic_write_json(PENDING_ORDERS_STATE, state)` at `:2419` (a write failure drops all steers to prevent double execution).

**4. Gate-site scope — PASS (no unbound path).** `state` (`:1764`, early-return on `None`), `changed` (`:1771`), `oid` (`:1817`), `direction` (`:1872`, invalid values `continue` above), `_escaped` (`:1932`, per-order init **before every branch** — the F-1 fix), `coin`/`px` also above. Everything from `:1872` to the gate site is sequential inside the same per-order `try`. Blast radius if something *were* unbound: the per-order `except` at `:2416` logs `pending order entry error (skipped, cycle continues)` and `continue`s → **one order, one cycle** (the remaining rungs of the cycle are unaffected). Fail direction is safe (no fill that cycle), not fail-open.

**5. Exec stamp chain — PASS after BUG-122.** `brain.py` `trade add` defines **both** `--experiment` (`:1721`) and `--exp-metadata-json` (`:1762`) on the same `add_parser` subparser; `args.experiment` → `add_trade(experiment=...)` → `_col_map[23] = 'experiment'` → the INSERT's 46 params are `_params = [row[2] for row in _col_map]` against 46 `%s` in the same column order (verified column-by-column) → `trades.experiment` holds `rung_fill_governor:v3_takeoff`. `position_manager` close: `ab_data_present = bool(experiment and experiment != 'None')` ✓; `exp_str.split('|')` → single part → `split(':', 1)` → `test_name='rung_fill_governor'`, `variant_id='v3_takeoff'` ✓. **ON CONFLICT upsert parameter order: correct** — 11 placeholders (`VALUES` 6 + `DO UPDATE` 5) against 11 params in exactly that order (wins/losses/pnl/pnl_usdt repeated for the update set, then the win-rate CASE term). psycopg2 `%s` everywhere; the SQLite paths in the changed code use `?`. `sl_dist` is passed to `_record_ab_close` but **unused** inside it (grep), so a NULL `sl_distance` does **not** gate the A/B write — the real gate is `ab_data_present`.

**6. Registry — PASS.** `get_ab_variant` reads `cfg['enabled']` (top-level gate, `:63`), `test['name']`, `variants[].enabled` (`:70`), `variant['id']`, `variant['weight']` (defaults 1), and returns the whole variant so `params` rides along ✓. `ab_optimizer.run_evolution` gates on `test.get('enabled', True)` (`:509`) and reads `name`/`variants`/`weight`/`config` ✓. Fields present but "extra": test-level `description` — **not** ignored (read by `get_evolution_snapshot:587`); variant `name` — read (W&B log). Fields omitted but defaulted everywhere: `weight` (1), test-level `enabled` (True), `config` ({}) — nothing the engine needs is missing. **No test-level `enabled` key exists**, and note `get_ab_variant` does **not** check a test-level flag (only `ab_optimizer` does) — harmless today, worth knowing before anyone sets `enabled: false` on a test expecting draws to stop. **Enabling the top-level flag affects no other test:** the `.bak` was `{"tests": []}` with no top-level `enabled` (so every lookup returned `{}` before); `flip-trade-strategy` / `sl-distance-test` (the only other names called, from `hl-sync-guardian`) still resolve to "test not found" → `{}` — identical behavior, confirmed by diffing `config/ab_tests.json.bak-20261209` against the live file.

**7. Round-trip test honesty — CHANGES-REQUESTED (now fixed).** It proves the **exec half only** (the cmd carries both stamps) and sets `_ab_arm` by hand, so it stubbed out precisely the two lines that were broken: the gate-site draw (Finding 1) and the payload bridge (Finding 2). The monitor line `order["_ab_arm"] = _gv["id"]` was covered by **no** test. **Minimal check — shipped:** `test_pending_machine` group 12 drives the real `_monitor_pending_orders_impl` with the real `get_ab_variant` (only `psycopg2.connect` / `subprocess.run` / equity stubbed, as the suite already does) and asserts the **emitted steer payload** carries `_ab_arm` ∈ the registry's enabled ids — one assertion that fails on either defect. Group 13 covers the cool-off clock. **Residue:** no `btc-auto-ladder-stamp-test` anywhere under `data/` or `config/` (grep exit 1), no `z_defer_ts` in the live state (109 entries), and the test can no longer touch it: it reassigns `TW.PENDING_ORDERS_STATE` / `TW._PENDING_STATE_LOCK` to a `mkdtemp` **before** the exec, and both the load (`_load_orders_state`) and the write (`atomic_write_json(PENDING_ORDERS_STATE, ...)`) resolve the module global at call time; restored in `finally`. **One residual, LOW:** the test's fake stdout (`✓ Added trade #999999`) triggers `_stamp_fill_context`, which opens a **live brain-DB connection** (`get_db()` → `_secrets.BRAIN_DB_DICT`) and runs `SELECT entry_price FROM trades WHERE id=999999` — no row → returns before any write, `finally: conn.close()` ✓. Read-only, closed, but it is an unpatched live-DB touch inside a unit test.

**8. Common patterns.** `%s` (psycopg2) vs `?` (SQLite) correct on every path touched. Cursors: `_record_ab_close` closes `cur`/`conn` on the success path (on a `conn.commit()` failure the outer `except` logs and leaves the conn to GC — pre-existing, LOW); `hermes_ab_utils`' Thompson query has no `try/finally` around connect→close (same pre-existing LOW); `_stamp_fill_context` closes both connections in `finally` ✓; `_rip_climax_defer` closes the read-only SQLite handle and double-guarded on failure ✓. **No `ai_decider` import** in any changed file (grep clean). **W&B:** 3 offline run dirs exist (2 × 2026-04-16, 1 × 2026-12-09 19:51:47 — before these commits), 128 K total; the battery created none. The cache does **not** prevent per-cycle duplication in the real flow: `_ab_variant_cache` and `_wandb_run` are process-local and `pending_order_monitor` is a fresh `subprocess.Popen` every minute, so `get_cached_ab_variant` would have created ~1 run dir per cycle while a rung sat at the gate site (and `wandb.init` latency on the fill path). The fix draws via `get_ab_variant` (zero W&B, 2 short DB queries per gate-site visit, ~113 ms measured end-to-end including interpreter start). Outcome telemetry is untouched: `record_ab_outcome` still logs to W&B + `wandb-local/ab-tests.jsonl` on close.

## Uncertainties / not verified

- **Which escape-bypass scope is wanted (Finding 6)** — reported, not decided; I did not change trading behavior on an intent ambiguity.
- **Spawn design (Finding 7)** — reported, not built.
- I did **not** run the live pipeline or place a real fill; production behavior after the fix is inferred from the monitor-level tests that drive the shipped code, plus executed unit/differential checks.
- I did not verify `ab_results` end-to-end against the live DB (no trade was closed during this audit); the parse + upsert were verified by code-path and parameter-count/order inspection, and `ab_data_present`/`split(':', 1)` semantics by reading.
- Concurrent-session files in the working tree (automation logs, `brain/associative_memory.db`, signal candidates, trendline verdicts) were **not** staged; only the four audit-owned files were committed.
