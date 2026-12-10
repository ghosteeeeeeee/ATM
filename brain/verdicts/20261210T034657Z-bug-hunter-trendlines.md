# Bug-hunter verdict — the trendline subsystem

**Run:** 2026-12-10T03:46:57Z · **agent:** bug-hunter-trendlines · **scope:** commits `0ef2e6d1..acc9baf6`
**Tracker:** `automation/bugs.json` → **BUG-128 … BUG-137** (8 fixed, 2 OPEN for the CEO)
**Fix commit:** `9a394f52` (+ the tracker/verdict commit that follows it)

## TL;DR

10 findings on the trendline stack: **1 HIGH, 4 MEDIUM, 3 LOW fixed and verified by running the code**, **2 OPEN** (dead config/code and the re-fire semantics — both need the CEO's word). Nothing in the SHADOW gate leaked: with `add_signal` monkey-patched, a full run makes **0** emission calls. The full battery is green after every fix (8/8 suites).

---

## What was audited (read end-to-end, not skimmed)

| # | File | What was traced |
|---|------|-----------------|
| 1 | `scripts/trendlines.py` (495 L) | all 3 pairs, the 3 fitters + the pierce gate, `swings_tf`/`swings_major_tf`, `_line_entry`, `live_knits`, `_last_peak_break`, `break_check`, `wiggle_cancelled`, `atr_tf`, `_price`, `_parse_ts` |
| 2 | `scripts/signals/trendline_break.py` (216 L) | `_last_closed`, per-pair ATR/`tf_min`, the 6-line break loop, event-not-state, expiry, wiggle, maturity gate, the shadow/live split, state I/O |
| 3 | `scripts/hermes_constants.py` | the TRENDLINE_* block (L2271-2288) + grep for every reader |
| 4 | `scripts/ladder_api.py` (489 L) | `trendlines()`, `feed['trendlines']`, the 14-15s cost, `stats()`/`chart_trades()` cursor discipline |
| 5 | `web/ladder.html` (787 L) | `drawTrendlines`, `renderTrendlines`, the `load()` call, the served copy |
| 6 | `analysis/test_trendlines.py` (177 L) | which asserts are module invariants vs market state |
| 7 | `scripts/signals/__init__.py` | the registry entry + the `enabled`-string resolution |
| — | `brain/2026-12-09_trendline-break-spec.md` | the spec the code must match (134 L) |
| — | `data/trendline_shadow_state.json`, `logs/signals.log` (387 MB), `candles.db` | the live artefacts |

---

## FIXED — BUG-128 … BUG-134, BUG-137

### BUG-128 [HIGH] — the wiggle **expiry** was hardcoded to 15 min/bar
*Files:* `scripts/signals/trendline_break.py`

- **Symptom:** `if st and (ts-fired)/60 > TL.WIGGLE_BARS * 15` while `wiggle_cancelled(...)` receives `tf_min`. For `lineB` (5m) the state lived **60 min instead of 20**, for `live` (1m) **60 min instead of 4** — and while it lives, `if st: continue` swallows every genuine re-break. The spec's "a subsequent fresh close-through = a NEW signal" never happened for 2 of the 3 pairs.
- **Root cause:** the literal predates the three-pair TF map (`b8c49a64`); the pair's `tf_min` was wired into the wiggle check but not into the expiry that shares its window.
- **Fix:** `TL.WIGGLE_BARS * 15` → `TL.WIGGLE_BARS * tf_min`.
- **Verified (repro, patched state loaders — the real state file untouched):**
  ```
  BEFORE: fired 10 min ago (past the 4-bar/4-min wiggle window), close 1,050pts beyond the line
         RESULT: emitted=0  state_written=[]      FAIL — the re-break was swallowed
  AFTER : TRENDLINE-SHADOW live LONG would-fire [two_point] close 49,000 vs knit 47,950 (+1,050pts, n=20 touches=5 pierces=—)
         RESULT: emitted=1  state_written=['live:long']   PASS
  ```
  Severity is HIGH despite shadow-only today: it silently drops events for 2/3 pairs and becomes a live-signal defect the moment `TRENDLINE_SHADOW` flips.

### BUG-129 [MEDIUM] — the chart drew a **different fit** than the table's knit
*Files:* `web/ladder.html` → copied to `/var/www/hermes/ladder.html`

- **Symptom:** `renderTrendlines` shows `line_now` from the API's `method_primary`, `drawTrendlines` hardwired `e.two_point||e.touch||e.ols`. Measured on the live feed:

  | line | table knit | chart (old) | chart (new) |
  |---|---|---|---|
  | lineA.top | 47,296 | 47,126 (+169) | 47,296 |
  | lineB.top | 54,741 | **50,826 (+3,916)** | 54,742 |
  | lineB.bottom | 51,730 | **53,012 (−1,282)** | 51,730 |

  The CEO's screenshot review was reading lines that were not the reported knits.
- **Root cause:** the pen-draw-first order was added for the FLOOR's primary (`b8c49a64`) and then hardcoded for all six lines instead of following `method_primary`, which exists exactly so chart and table agree.
- **Fix:** `const fit = (e.method_primary && e[e.method_primary]) || e.two_point || e.touch || e.ols;` + the served copy re-synced.
- **Verified:** node over `/var/www/hermes/data/ladder.json` → `new_draw == table_knit` for all six (Δ 0/±1 float rounding); `diff web/ladder.html /var/www/hermes/ladder.html` → identical.

### BUG-130 [MEDIUM] — one missing `prices.json` wiped all six knits
*Files:* `scripts/trendlines.py`

- **Symptom:** `feed['trendlines']` came back `{'_error': "[Errno 2] … prices.json"}` → the dashboard showed *no data* on all six rows and drew no lines for the whole outage.
- **Root cause:** `_price()` was called **first** inside `live_knits`' single catch-all with no guard of its own — an optional *display* input took the DB-driven fits down with it. The module's "fail-open everywhere" contract did not hold.
- **Fix:** `_price()` try/excepts → returns `0` (the status loop already skips a falsy price); the knits still render.
- **Verified:**
  ```
  BEFORE: live_knits() with no prices.json -> _error="[Errno 2] …" lines_with_data=0/6   FAIL
  AFTER : live_knits() with no prices.json -> _error=None lines_with_data=6/6            PASS
  ```
  (data dir with the candle DB symlinked — WAL sidecars included — but no `prices.json`)

### BUG-131 [MEDIUM] — `prices.json` written non-atomically (the trigger for BUG-130)
*Files:* `scripts/price_collector.py`

- **Symptom:** `with open(TTL_FILE,'w')` truncates in place; every concurrent reader (`trendlines._price`, `ladder_api.live_price`, `trade_watchdog`, `hype_cache`, `pending_order_monitor`) can catch a half-written file → `JSONDecodeError`. It also nulls `ladder.json`'s `price` field.
- **Root cause:** the one JSON writer in the repo that did *not* do tmp+`os.replace` (atr_cache, cell_stats, ceo_dashboard_api, … all do).
- **Fix:** write `TTL_FILE + '.tmp'` then `os.replace`.
- **Verified:** `py_compile` OK; the `hermes-price-collector.timer` cycle started 03:34:58 (edit landed 03:31:16) wrote `prices.json` at 03:35:02 → valid JSON, BTC price present, **no `.tmp` residue** (`ls data/prices.json*` → only `prices.json`).

### BUG-132 [LOW] — the orphaned legacy state key lived forever
*Files:* `scripts/signals/trendline_break.py`

- **Symptom:** the state file held `{"short": …}` from the pre-pair key format next to `lineA:long`/`lineB:short`. `run()` only ever builds `f'{pair}:{direction}'`, so the old key was never read, never expired, never removed (age at audit: **473 min**, unchanged across 3 runs).
- **Root cause:** `_load_state` returned `json.load` verbatim; the key rename had no migration.
- **Fix:** `_load_state` drops keys outside `STATE_KEYS` (the six `pair:direction` keys, derived from the shared `PAIRS` tuple), **persists** the pruned file and logs one line.
- **Verified:**
  ```
  [trendline] pruned 1 stale state key(s) (old key format, never read): ['short']
  keys: ['lineA:long', 'lineB:short']          # second run prints no prune line
  ```

### BUG-133 [LOW] — "no data" rows were counted as ARMED
*Files:* `web/ladder.html` — `armed = 6 - broken - immature` ignored the no-data early-return.
**Fix:** `nodata++` on that row, `6 - broken - immature - nodata`.
**Verified (node):** a feed with 2 no-data rows → old `4 armed`, new `2 armed` (broken=1, immature=1, nodata=2); on the live feed `2 broken · 3 armed · 1 immature (nodata=0)` = 6.

### BUG-134 [LOW] — `ladder_api` leaked a PG connection on every error path
*Files:* `scripts/ladder_api.py` — `conn = get_db_connection()` inside `try`; the `except` returned without closing, at a 14-15s cadence.
**Fix:** `conn = None` before the `try` + a guarded `conn.close()` in both `stats()` and `chart_trades()`.
**Verified:** injected failure (`brain.get_db_connection` → cursor whose `execute` raises):
```
stats() -> {'error': 'boom'}      conn_closed= True
chart_trades() -> []              conn_closed= True
PASS: both error paths close the connection
```

### BUG-137 [LOW] — the dark LIVE path hardcodes `timeframe='15m'`
*Files:* `scripts/signals/trendline_break.py` — `add_signal(..., timeframe='15m')` labels the 5m and 1m pairs as 15m the moment the shadow flips. Leftover from the 15m-only build.
**Fix:** `timeframe=tf` (the pair's own TF, already in scope).
**Verified:** with `TRENDLINE_SHADOW` patched False and `add_signal` captured:
```
emitted 2 add_signal calls: [('LONG', '15m'), ('SHORT', '5m')]
PASS: each emission carries its own pair TF (no hardcoded 15m)
```

---

## OPEN — left for the CEO (tracked, not touched)

### BUG-135 [LOW, OPEN] — dead trendline config + dead code
`grep -rn "TRENDLINE_BOTTOM_T0|TRENDLINE_PEAK_LOOKBACK_H|TRENDLINE_BOTTOM_LOOKBACK_H|PEAK_LOOKBACK_H|BOTTOM_LOOKBACK_H|_last_peak_break" --include=*.py --include=*.html .` → **only definition sites and comments**. Provably unread:
- `hermes_constants.py`: `TRENDLINE_BOTTOM_T0`, `TRENDLINE_PEAK_LOOKBACK_H`, `TRENDLINE_BOTTOM_LOOKBACK_H`
- `trendlines.py`: `PEAK_LOOKBACK_H`, `BOTTOM_LOOKBACK_H`, and `_last_peak_break()` (**0 callers** — the since-break auto-rule died with the dictated windows)

**Not removed:** the constants file header says *ask T before changing values*, and these are the documented REVERT path for re-enabling the auto rule. **Ruling needed: delete, or keep as the revert path?**

### BUG-136 [MEDIUM, OPEN] — a *persistent* break re-fires every wiggle window
`grep -a "TRENDLINE-SHADOW" signals.log | awk '{print $2,$3,$4}' | sort | uniq -c`:
```
19 lineA LONG would-fire     18 lineB SHORT would-fire     10 live SHORT would-fire      3 live LONG would-fire
```
lineA has been ~1,800-3,000pts beyond its top since the original break — those are **re-logs of one transition** (~6 events × 3 fits), not "fresh close-throughs" (spec §3). The state expires on a timer, so the next run fires again on the still-broken line.
**Not changed:** the alternative (clear the state when the break no longer holds → true one-event-per-transition, no timer) would *also* remove the timer's rate-limiting in chop, and it would change the 7-day shadow dataset mid-collection. **Ruling needed: keep the timer (one event per window) or switch to the transition test?**

---

## Suspects (a)-(h) — independent verdicts

| # | Suspect | Verdict | Evidence |
|---|---------|---------|----------|
| a | orphaned state keys linger forever | **CONFIRMED → BUG-132 (fixed)** | `cat data/trendline_shadow_state.json` held `{"short": …}`, age 473 min, never visited by the loop |
| b | `_last_peak_break` dead | **CONFIRMED (dead, 0 callers)** | `grep -rn _last_peak_break` → the `def` alone. Reported as BUG-135, **not deleted** (documented revert path) |
| c | the C top's `t0` older than the 48h chart window | **NOT a bug** | `findIndex(b.t>=fit.t0)` returns **0** naturally when `t0` predates the window (the first bar already satisfies `t≥t0`); `-1` only if `t0` is in the *future*, which no fit can produce (anchors ≤ now, `t0 = pts[0][0]`/anchor). `lineA.top` (12-07 08:45) is the old case and draws from the left edge at the correct value `val(c[0].t)` |
| d | touch-max fit instability | **CONFIRMED, contained, unchanged** | the band flickers with the ATR: lineA.top `touches` 4→3, `line_now` 47,045→47,296 between two refreshes 20 min apart; the log once showed `live SHORT … touches=4` while today's run gates it `IMMATURE touches=2`. Contained because the CEO's dictated lines (the floor, the C top/bottom) use the deterministic `two_point` primary — only lineA.top/lineB sit on the touch-max, which is the spec's winning fit (+591 median in the causal replay). Status never flapped (BROKEN with a +1,800pt gap both times). Left alone: it is the designed A/B, not a defect |
| e | the api's per-call `structure_analysis` re-execution cost | **DISMISSED with numbers** | `structure_analysis exec_module` = **0.2 ms**; `live_knits()` = **28-44 ms**; whole `ladder_api.py` run = **0.28-0.35 s** on a 14-15 s timer ≈ 2.5% duty. The module has no import side effects (defs + constants only, `if __name__ == '__main__'` guard) |
| f | the wiggle's per-TF bar math | **SPLIT: the function is right, the caller was wrong → BUG-128** | `wiggle_cancelled`: `(ts-fired)/60.0 > WIGGLE_BARS*tf_min` = minutes vs minutes, correct for 1m/5m/15m (test 5 asserts all four cases). The **expiry** beside it used `*15` |
| g | SQL/cursor/finally issues | **1 real leak → BUG-134 (fixed); the trendline code is clean** | `swings_tf`, `swings_major_tf`, `atr_tf`, `_last_peak_break` (trendlines) and `_last_closed` (signal) all `finally: con.close()`; `ladder_api.stats/chart_trades` leaked on the *error* path only |
| h | `_price()` failure → whole `live_knits` except-branch | **CONFIRMED, the fail-open was NOT graceful → BUG-130 + root cause BUG-131** | repro: 0/6 lines + `_error` set → now 6/6 lines; the write side was non-atomic (fixed) |

---

## Checked and CLEAN (with the receipts)

1. **SHADOW mode emits nothing.** `grep -n add_signal scripts/signals/trendline_break.py` → the only call site is the `else` of `if TRENDLINE_SHADOW:` (L185/197). Runtime proof with the real data: `signal_schema.add_signal` monkey-patched → `shadow run emitted= 0 add_signal calls= 0  PASS`.
2. **The full battery, after every fix** (final run):
   ```
   test_trendlines.py        PASS — the three pairs knit, the break fires on the CEO's window, the wiggle cancels inside 4 bars, the dashboard knits are sane
   test_b1_leg_freeze.py     PASS    test_b3_fill_context.py   PASS
   test_s1_anti_bounce.py    PASS    test_pending_machine.py   ALL PENDING-MACHINE TESTS PASS
   test_rip_climax.py        ALL PASS (13/13)   test_spike_state.py  ALL PASS (8/8)
   test_manual_exit_manager.py  20 passed, 0 failed
   signals/trendline_break.py → [trendline] run complete: 0 shadow events
   ladder_api.py → price=48994.5 candles=192 … stats_n=10   (0.28s)
   ```
3. **The served HTML matches the repo copy.** `diff web/ladder.html /var/www/hermes/ladder.html` → identical (re-copied after the fix).
4. **The DB tables exist:** `['candles_1m', 'candles_15m', 'candles_1h', 'candles_4h', 'candles_5m']` (read-only URI, no writes attempted).
5. **The registry entry.** `'trendline_break'` → `enabled: 'TRENDLINE_ENABLED'` resolved by `getattr(hc, enabled, False)` = `True`; `_run_signal` passes the prices dict because `run(prices_dict=None)` has `co_argcount == 1`. The 63 `TRENDLINE` lines in `signals.log` prove it runs.
6. **The test's market-state asserts are NOT flaky** (this was the flagged risk). ATR-band sweep on the real peak set:
   ```
   atr x0.3…x3.0 : touch_touches>=3 holds, tch.pierces(0) <= ols_pierces holds   (every step)
   atr x0.2      : touch_touches=2 → the assert would fail (a 5× ATR collapse)
   ```
   So `assert tch['touches'] >= 3` and `assert tch['pierces'] <= ols_pierces` hold across a 10× band range — **left as asserts**, not weakened. The values the file *prints* (touches/pierces/gap/status) are the market state, exactly as its own comment says.
7. **`fit_touch`'s ranking is correct.** Lexicographic `(fewest pierces, most touches)`, deterministic tie-break (first pair in window order wins), `a`/`t0` consistent with `line_value`. No bug.
8. **`fit_two_point`'s side rule matches the spec** (resistance = max→last, support = first→last, degenerate max-is-last → first), and the floor/C anchors reproduce the CEO's numbers (`test_trendlines` asserts 46,191 ±60, 51,054 ±60, 50,642 ±150 — all PASS).
9. **Cursor discipline in the trendline code** — every DB reader closes in `finally` (grep + read of all five sites).
10. **The historical `knit error: name 'swings_major' is not defined`** — exactly **1** occurrence in 4.34 M log lines (an edit-window transient); `import trendlines; hasattr(trendlines,'swings_major')` → `True` today. Not reproducible.
11. **No torn state file:** `_save_state` already does tmp + `os.replace` (verified by reading it; and the file parses cleanly after every run).

---

## Observations recorded, deliberately NOT changed

- **`is_closed=1` lags the window end by ~7-15 min** (shared candle pipeline, not trendline code). Measured: at 03:37:16 the 15m bar `03:15` (ended 03:30) was still `is_closed=0`; the 03:37:28 collector cycle reported `candles_15m: last closed window 03:15:00`. Effect: `_last_closed('15m')` — the bar every break is judged on — can be 1 bar stale, so breaks are *detected* late (not wrongly). Owned by `price_collector._aggregate_tf`, out of this audit's scope; needs its own investigation.
- **The shadow log lines carry no timestamp** (`TRENDLINE-SHADOW …`), so `awk '$0 >= "date"'`-style dating is impossible — consistent with the other signals' lines, so not changed. Grep the substring instead.
- **`add_signal(..., confidence=65, price=close)`** is hardcoded in the dark live path (phase-2 tuning, per spec §5), and the state file has no cross-process lock (the only writers are the 60 s signal cycle and manual runs; `_save_state` is already atomic). Not changed.
- **The `live_knits` fail-open is coarse** (one `try` around all six lines): a DB error still takes the whole feed down. Narrowing it per-pair would be a bigger refactor than the bug class deserves — `_price` (the realistic failure) is now guarded, and `ladder_api.trendlines()` has its own guard.
- **Two docstrings were lying** and were corrected as part of the fixes: `live_knits` still described lineB as "windows start at `TRENDLINE_BOTTOM_T0` → now" (it is the bounded `TRENDLINE_B_T0..T1`), and the signal's header still described the pre-pairs peak/bottom build.

## Final battery (run after the last edit)

All 8 suites green (output in *Checked and CLEAN* §2), `python3 -m py_compile` OK on all four edited Python files, `ladder.json` regenerated with `_error=None` and all six lines present, `trendline_shadow_state.json` = `['lineA:long','lineB:short']` (no orphans), served `ladder.html` identical to the repo copy.
