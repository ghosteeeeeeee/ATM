# bug_hunter verdict — record-accuracy fixes (dd153ad3 + backfill)

**Timestamp:** 2026-12-11T03-03-05Z
**Auditor:** bug-hunter-accuracy (bug_hunter subagent)
**Scope:** `git show dd153ad3` (brain.py close-pnl priority + pct basis, hyperliquid_exchange.py updateLeverage WARN + leverage readback, brain.py leverage_confirmed INSERT) and the executed 74-row backfill.
**Overall:** 1 real bug found and FIXED (BUG-138, the readback was dead code), 1 follow-up registered (BUG-139, OPEN), battery 7/7 + new test 4/4.

---

## Area 1 — Close-pnl priority (`_close_trade_impl`) : CHANGES-REQUESTED (the shipped change is a provable no-op; contract itself is safe)

**The BUG-028 manual-override contract IS preserved — AGREE, with evidence:**
- `brain.py:1230-1232` (pre-existing, present in `dd153ad3^` too): `if pnl_usdt is not None: skip_hl = True` — an explicit `--pnl` forces `skip_hl` BEFORE the `if not skip_hl:` HL lookup at 1234, so `get_realized_pnl` is never called and `hype_pnl_usdt` stays `None`. The new condition at 1269 (`pnl_usdt is not None and hype_pnl_usdt is None`) is therefore **always true whenever `pnl_usdt is not None`** — the CEO's `--pnl` still wins unconditionally. Not ignored, not a regression.
- Caller census (every route into `close_trade`/`_close_trade_impl`):
  - `brain.py:1869` CLI close — the ONLY source of a non-None `pnl_usdt` (`--pnl`, brain.py:1786 "Manual PnL override"). Deliberate manual correction → still wins. ✓
  - `hl_fill_monitor.py:649` — no `pnl_usdt`, no `skip_hl` → venue path. ✓
  - `profit_monster.py:256-261` / `cut_loser.py:258-263` — CLI close with `--skip-hl`, NO `--pnl` → `compute_close_pnl` signal calc (neither venue nor caller estimate). ✓
  - No caller passes an estimate intending to override the venue — so nobody "silently loses" to the venue.

**Finding (why CHANGES-REQUESTED):** the commit's claim "the HL ground truth survives the caller's estimate" describes behavior that **cannot execute** — `hype_pnl_usdt is not None` while `pnl_usdt is not None` is unreachable (negative control: old logic on the real position shape → `None`; code path traced line-by-line). Fix 1 changes nothing versus the parent commit. The paired/add combined-PnL vectors that actually exist are NOT covered by it:
- `hyperliquid_exchange.py:987` — `get_realized_pnl` returns `sum(f["closed_pnl"] for f in close_fills)` over the whole window since `open_time` (fallback: last 24h). Two DB rows open on the same coin (the `--force` second tranche, brain.py:744) closed seconds apart → the second close records the coin-level combined PnL. Untouched by dd153ad3.
- `position_manager.py:1434-1439` (the `hype_realized_pnl_usdt` fallback) and the guardian's own UPDATE writes (`hl_sync_guardian.py:637,3357,...`) — coin-level venue values assigned per-row; brain's close path is not even in that writer set (brain.py:1324 "guardian does NOT route through this function").

**Recommendation:** either delete the dead `and hype_pnl_usdt is None` clause (keep BUG-028 as-is) and fix the real vectors — bound `get_realized_pnl`'s window per-position (e.g. end at the sibling close time, or net out prior closes) — or explicitly document that fix 1 was belt-and-suspenders. Do NOT make the venue beat `--pnl` — that would break BUG-028.

## Area 2 — The pct basis (`hype_pnl_pct = hype_pnl_usdt * lev / calc_notional * 100`) : PASS (bindings safe, consumers OK) + 1 finding

- **Bindings:** `lev` bound at brain.py:1211 (`float(stored_lev or 1)` — never 0/None), `calc_notional` bound at 1220-1223 before every branch; both precede the new block at 1289. Early returns (no row / status≠open) exit before it. **No NameError, no ZeroDivision path** (guarded by `if calc_notional:`). The `if lev else` fallback branch is dead (lev ≥ 1) — harmless.
- **hype_pnl_usdt cannot be None at the pct block:** all three paths fill it (caller estimate / HL truth / `compute_close_pnl`, which returns `(0.0,0.0,0.0)` at worst). Edge: `calc_notional == 0` (amount_usdt explicitly 0) now writes `pnl_pct = NULL` where the old code wrote `0` — unreachable in practice (add_trade rejects below `HL_MIN_NOTIONAL_USDT`), noted only.
- **Consumers:** `trade_watchdog.py:1019` divides `pnl_pct` by leverage to get price terms and its own comment says "pnl_pct is account% (price% x leverage)" — it expects the NEW margin basis (the old unleveraged rows were wrong for it). Win rates / `is_win` / Hebbian / correlation / `signal_outcomes` are sign-based → unaffected (both bases preserve sign). Magnitude aggregators: `cell_stats.py:128,241` (`avg_pnl_pct`, `total_pnl_pct`, PF) and `ab_results.total_pnl_pct` sum `pnl_pct` across eras → mixed-basis history skews them (quantified below). **No consumer silently broke; magnitude KPIs are the exposure.**
- **Finding → BUG-139 (OPEN, MEDIUM):** brain.py:1223 `calc_notional = amount_usdt * lev` fallback contradicts `fee_notional`'s BUG-099 docstring ("amount_usdt IS the position size sent to HL … NEVER amount x leverage"). Venue evidence: `hl_notional/amount` averages 0.90–1.01 in **every** month 2026-05→12 (0 rows ever match `amount×lev`). Effect on `hl_notional IS NULL` closes: the `--skip-hl` compute path stores `pnl_usdt = move×amount×lev` (inflated ×lev — measured `pnl/(amount×move)` ≈ lev, 46 rows ≥$0.05 since Oct, e.g. #17014: 11.01 at 10x), while the venue path on the same row shape yields an unleveraged pct (`hype×lev/(amount×lev)` = raw move) — two different wrong answers, and they disagree with the backfill formula (`venue×lev/amount`) on exactly those rows. **Not shipped**: two conflicting documented decisions in-repo (2026-08-21 "amount is MARGIN" vs 2026-11-22 BUG-099) and the fix needs one venue cross-check (compare one live hl-NULL row against HL `closedPnl`) before changing money math. Proposed one-liner: `calc_notional = amount_usdt`.

## Area 3 — The readback in `mirror_open` : CHANGES-REQUESTED → FIXED this pass (BUG-138, HIGH)

- **REAL BUG:** `get_open_hype_positions()` (hyperliquid_exchange.py:828) returns a **dict keyed by coin** — `{coin: {size, direction, entry_px, unrealized_pnl}}` — with **no `leverage` key at all** (brain.py:907 documents: "returns a DICT keyed by coin, not a list"). The dd153ad3 readback did `_pos.get('positions')` → always `None` → the loop never ran → `conf_lev` was **always `None`** → the LEVERAGE MISMATCH warn never fired and brain always recorded the requested leverage. Negative control run: old logic on the real shape → `None`. The readback feature shipped dead.
- **Fix (shipped):** read via `get_open_hype_positions_curl()` (same coin-keyed shape, carries `leverage: float`), direct coin lookup: `(_pos.get(token.upper()) or {}).get('leverage')`.
- **Right position:** HL nets same-coin positions — `clearinghouseState` yields ONE `assetPosition` per coin (the fn builds `out[coin]`, one entry per coin by construction), so the match IS the merged position's venue leverage; there is no "older vs just-opened" ambiguity on Hyperliquid.
- **Safety / fail-open:** the read is inside `try/except` (exception → log, `conf_lev=None`, fill untouched) and the fn itself returns `{}` on error; one extra `clearinghouseState` POST per open (subprocess curl, 15s timeout) — same call brain already makes once for verification, well within HL `/info` limits. **Never fails the fill** — proven by tests 3 and 4.
- **All success returns carry the key:** both Market and filled-Limit paths converge on the single shared `return {...}` (line ~1380); the maker partial-fill branch does not return early; maker-miss/reject paths are `success: False` where brain reads nothing (`_conf_lev=None` → no change). `brain.py:894-898` prefers `leverage_confirmed`, falls back to the request, and the INSERT (`brain.py:991 leverage`) is downstream of that assignment. ✓

## Area 4 — Backfill effects : PASS (residue quantified; follow-up recommended)

- **Drift check re-run (as specified):** `ABS(pnl_usdt - (fees::json->>'net_pnl')::numeric) > 0.05` on closes since 2026-10-01 with fees present → **0 rows** (denominator: 1,192 rows with fees; 361 closes since 10-01 have fees NULL and are not comparable).
- **#17372 / #17375:** `leverage=40` ✓, `pnl_usdt=0.24` ✓, `pnl_pct=84.5279 / 85.9779` ✓ (expected ~84.5/86.0), fees `net_pnl=0.236678 / 0.240738` (drift 0.0033/0.0007 ≪ 0.05).
- **ab_results `rung_fill_governor`:** v1 = `total_pnl_usdt 0.241, total_pnl_pct 86.07`; v2 = `0.237, 84.64` ✓ exactly the commit's stated venue values (internally consistent: 0.241×40/11.2 = 86.07).
- **Mixed-basis residue** (basis classifier on closed rows, `r = pnl_pct×calc_notional/(pnl_usdt×100)` vs `leverage`/`1`, `|pnl_usdt| ≥ 0.05` to suppress 2-dp rounding noise):
  - since 10-01 (n=985): **893 margin-return (new basis), 34 unleveraged, 58 other/inconsistent** → 92 rows (9.3%) still off-basis. The 34 unleveraged are `hard_sl` 20, `trail_sl` 7, `HL_CLOSED` 4, `hard_tp` 3 (position_manager/guardian writers, last one 12-06).
  - all-time (n=4,641): 2,969 margin / **1,543 unleveraged** / 129 other → the pre-10-01 history is 33% unleveraged.
  - the "other" cohort since 10-01 is dominated by rows matching `pnl×lev/amount` (the backfill's own formula) — correct when `hl_notional ≈ amount`, but the current brain formula gives a different answer on `hl_notional IS NULL` rows (BUG-139 above).
- **Follow-up pass:** warranted **only for magnitude KPIs** (cell_stats avg/total/PF, ab totals, any $/%-threshold reporting over full history). Sign-based KPIs (win rate, is_win, Hebbian, watchdog direction detectors) are unaffected. Recommended: one nightly backfill recomputing `pnl_pct` for closed rows on the unified margin basis (and leaving `pnl_usdt` alone except where fees prove drift), OR a `pnl_pct_basis` column — the former is the lazier fix.

## Area 5 — `update_leverage` WARN fail-open : PASS

Monkeypatched end-to-end (`analysis/test_mirror_leverage_readback.py`): fake `update_leverage` returns `{"status": "err", "response": "leverage validation failed"}` → **WARN `updateLeverage REJECTED` prints** and `place_order` still runs, `success=True` (fail-open — the WARN can never block a trade); `status: "ok"` prints no false WARN. `py_compile` clean. The check only inspects `status` when the response is a dict, so non-dict/SDK-object responses are untouched.

## Area 6 — Common patterns : PASS

- Cursors: `close_trade` wrapper closes cur+conn in nested `finally` (brain.py:1181-1188); `add_trade` `finally: cur.close(); conn.close()` (1142-1143); no new SQL added by this commit (UPDATE at 1347 keeps `%s`, psycopg2 — correct; no `?`, no `***`).
- `ai_decider`: not imported/referenced in `brain.py`, `hyperliquid_exchange.py`, or the new test (grep exit=1).
- `py_compile`: `scripts/brain.py`, `scripts/hyperliquid_exchange.py`, `analysis/test_mirror_leverage_readback.py` → OK.

## Area 7 — Test battery : PASS (7/7) + new test 4/4

| Test | Result |
|---|---|
| analysis/test_b1_leg_freeze.py | PASS (exit 0) |
| analysis/test_b3_fill_context.py | PASS (exit 0) |
| analysis/test_s1_anti_bounce.py | PASS (exit 0) |
| analysis/test_pending_machine.py | PASS (exit 0) |
| analysis/test_rip_climax.py | PASS (13/13) |
| analysis/test_spike_state.py | PASS (8/8) |
| analysis/test_manual_exit_manager.py | PASS (20/20) |
| analysis/test_mirror_leverage_readback.py (NEW) | PASS (4/4) |

---

## Findings shipped this pass

| ID | Sev | Status | What |
|---|---|---|---|
| BUG-138 | HIGH | **FIXED (committed)** | `mirror_open` leverage readback was dead code (wrong shape contract) — fixed to the coin-keyed `_curl` fn + 4-test suite |
| BUG-139 | MEDIUM | OPEN | `calc_notional = amount×lev` fallback (brain.py:1223) contradicts BUG-099 — mixed pnl/pct on `hl_notional IS NULL` closes; one-line fix proposed, needs one venue cross-check |

Files changed: `scripts/hyperliquid_exchange.py` (readback), `analysis/test_mirror_leverage_readback.py` (new), `automation/bugs.json` (BUG-138/139), `automation/trading_log.md`.

## UNCERTAINTIES

- **The 74-row writer is not fully reconstructed:** the backfill overwrote the before-image, and no backfill script was committed (ad-hoc SQL). The two combined-PnL vectors named in Area 1 are proven to exist in code; which one produced the 74 rows (position_manager `hype_realized` fallback vs guardian UPDATE vs `get_realized_pnl` window-sum) is **not proven**. The drift check cannot retroactively distinguish them (fees net was computed from the same combined value in some paths).
- **BUG-139 population:** the ×lev inflation is measured on recent hl-NULL rows; older hl-NULL rows (pre-08-22) measure `pnl/(amount×move) ≈ 1`, i.e. they were written before the `×lev` fallback existed — history is mixed, only forward behavior changes with the fix.
- **Maker-path return key** verified by static trace (single shared return), not executed — the test suite exercises the Market path only; the maker path's 4s+ sleep loop was left out of unit scope.
- `get_open_hype_positions_curl()`'s leverage field verified against its source (line 587-594: `float(lev_data.get("value", 1))`) and against live-shape docs, not against a live call during this audit (no real order was placed — by design).
