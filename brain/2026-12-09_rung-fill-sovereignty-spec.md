# RUNG-FILL SOVEREIGNTY SPEC — the ai-trader-auto fill path

**Date:** 2026-12-09 · **Status:** SPEC — awaiting CEO decisions (D1–D5)
**Trigger:** the 12-09 bounce (46,191 → 50,987, +10.4% in 8h) — three long
rungs crossed, **zero fills**. CEO: "the ai-trader should not be subject to
other system brakes … if a legit rung is crossed it should add and literally
take ownership … we can't miss more opportunities like this."

---

## 1. The miss (verified evidence)

| Rung | Crossed | Machine path | What actually stopped it |
|---|---|---|---|
| `long 50000` (`…1796820182`, retest-style) | 14:47 | first_break → **STRAIGHT-LINE escape qualified** (price ran 1.54% past, no retest) → fill-ready | **RIP-CLIMAX (b) "creek zone" deferred every minute 15:53→16:42+** — "price within 1×ATR1h (658) below the recent peak 50,828" → then reclaimed 16:43, back to waiting cross#2 |
| `long 50750` (`…1796827383`) | 14:00 (H50,770) | poke → E1 unconfirmed → closed back inside → `retested` | cross#2 then deferred by the same creek-zone gate 17:12→17:19+ (peak now 50,987); one `momentum confirm data missing — fill deferred` fail-safe at 16:27 |
| `long 49250` (`…1795785038`) | days ago | `retested` **since 12-03 06:41 — 6 days stuck** | creek-zone defers again today (15:53→15:59+) |

Counterfactual (one escape-fill at ~50,300): the peak 50,987 = **+400–700pts
= +$0.73–1.27** at the standard $11.10/10x — per rung, three rungs, plus the
signal-side candidates the DailyFillCap blocked (see §3-R1: the cap is NOT on
this path).

## 2. Root causes (ranked by blame for this miss)

- **RC1 — RIP gate (b) is proximity without proof.** Code
  (`trade_watchdog._rip_climax_defer`): `if price < peak and (peak-price)
  <= 1.0*ATR1h: defer`. No direction check, no momentum/collapse check. In a
  658-ATR market ANY price within 658pts of the 60-min high defers — for a
  long crossing at a fresh high that is *always*. The gate's own origin case
  (64,603) also had gate (a)'s RSI-collapse (92.6→48.6); (b) alone has no
  evidence base — pure proximity. (agent-11's F-1 ATR fix made the math
  *correct* — and the semantics *wider*: 572→784 on 11-24, then 658 today.)
- **RC2 — the z-tier gate (z) starves the takeoff too.** `z in STRONG tier →
  defer` — a +10% rally keeps z at STRONG_POS for hours → every long fill
  defers during exactly the move the escape was built for (CEO takeoff
  thesis, 2026-11-20).
- **RC3 — the continuation-style branch has no escape** (latent): the escape
  check exists only in the `first_break and not _cont` branch; a rip-add
  continuation rung whose E1 confirm fails/deferred falls back to
  "retest-wait" with no escape path → starves. (Today's rungs were
  retest-style — RC1 is the live blocker — but the rip-add style hits RC3.)
- **RC4 — the ownership gates:** `opposite open → stays armed (no netting)`
  and `open NOT in profit → add deferred (no double-down on a loser)`. The
  first contradicts today's "add and take ownership"; the second contradicts
  it *only for losing opens* — which is also a standing CEO doctrine
  (2026-11-25: "if a trade is losing we shouldn't add and double down").
  → D1/D2 below.
- **RC5 — no stuck-state timeout:** `retested` for 6 days (49,250) with no
  force path; a stuck `first_break` also **suppresses fresh derivations** (the
  reach check counts it as "ready" — the same stall found on the short side
  after the 12-04 break).

## 3. The spec

**R1 — SOVEREIGNTY (risk stays, churn brakes go).** The
`btc-auto-*` / `ai-trader-pending` fill path (pending_order_monitor →
`_execute_pending_order` → brain.py trade add) is exempt by construction from
the decider/compactor brakes — **verified: `DailyFillCap` is printed only by
`decider_run.py`; brain.py never checks it.** Document this as a contract:
no new signal-path brake may be added without explicitly deciding whether the
rung path inherits it. **Remain** (risk controls, not opportunity brakes):
the rung's own SL, the $11.10 size, the serial one-per-cycle claim, the
kill-switch/vacation (CEO-level), and the exposure/heat cap — **D4**.
**Already sovereign:** the BANANA knife + RSI-45 floor (`--prearmed` skips
both — the documented ladder carve-out), S1 (shadow, short-only).

**R2 — THE TAKEOFF CARVE-OUT (fixes RC1+RC2).**
1. Gate (b) trips **only with the momentum-collapse signature** — require
   gate (a)'s condition (the 1m RSI topped ≥ `RIP_RSI_TOP` and collapsed
   below `RIP_RSI_BELOW`) alongside the proximity test. Proximity to a
   *rising* peak alone never defers. The 64,603 case still defers (it had
   the collapse) — the evidenced climax is untouched.
2. An **escape-qualified fill** (`_escaped`, ≥`MULTI_TOUCH_ESCAPE_PCT`
   straight-line, no retest) **bypasses (b) and (z)**: the displacement IS
   the takeoff proof. (This is what should have filled 50,000.)
3. Non-escape fills keep the (z) z-tier defer but it becomes **bounded**: a
   max cool-off (**D3**, rec: 30min) after which the rung fills if still
   crossed — the rung never starves inside a spike.

**R3 — ADD & TAKE OWNERSHIP (fixes RC4).** A qualified crossed rung fills:
flat → open · same-direction open **in profit** → add (as today) ·
same-direction open **not in profit** → **D1** (rec: keep the 11-25
winner-gate defer — it is the double-down ban) · opposite-direction open →
**fill and own** (open the rung's own hedge leg via the existing auto-hedge
machinery; the no-netting/stay-in doctrine is overridden for rung fills —
**D2**).

**R4 — CONTINUATION ESCAPE (fixes RC3).** Mirror the escape check into the
`elif crossed:` continuation branch: escape-qualified → fill, same bypass as
R2.2.

**R5 — STUCK-STATE TIMEOUT (fixes RC5).** A rung in `first_break`/
`retested` for > **D5** (rec: 6h) with price still beyond the trigger by ≥
escape → force-qualify and fill (through R2's gates). And: a stuck rung may
**not** count as "ready" for the reach check — it must not suppress fresh
derivations (the replenishment stall).

**R6 — MEASUREMENT.** Every rung fill already stamps `fc_*` (B3). Add a
weekly tally: defer-reason × gate × direction (which gate cost how many
fills), reviewed together with the S1 12-11 shadow decision.

## 4. What still legitimately blocks a fill (the honest list)

- The **evidenced climax**: gate (a)'s RSI-collapse signature (the 64,603
  pattern) — now the only way (b) trips; (z) until the cool-off expires.
- E1 displacement for non-escape fills (fail-safe defers stay).
- The rung's SL / size / serial / kill-switch / (D4) exposure cap.
- S1 shadow (short-only; the enforce decision 12-11).

## 5. Decisions needed (D1–D5)

| # | Question | My recommendation |
|---|---|---|
| D1 | Same-dir open **losing**: still defer the add (the 11-25 winner-gate) or add anyway? | **Keep the defer** — the double-down ban is a standing doctrine; the rung re-fires after the position recovers or closes |
| D2 | Opposite-dir open: fill and hedge (override no-netting)? | **Yes** — the auto-hedge machinery exists; "take ownership" = the rung's own leg |
| D3 | The (z) cool-off cap for non-escape fills | **30 min**, then fill if still crossed |
| D4 | Keep the exposure/heat cap on rung fills? | **Yes** — it bounds ruin, it's not a churn brake |
| D5 | The stuck-state timeout | **6 h** + the no-suppression rule |

## 6. Test plan (before enforce)

Extend `analysis/test_pending_machine.py` with driven cases: (i) the takeoff
scenario — price 1.5% past the trigger, z=STRONG_POS, no RSI-collapse →
**fills** under R2 (deferred today); (ii) the 64,603 signature — RSI 92→48,
price in zone → **still defers**; (iii) the escape-bypass of (z); (iv) the
continuation escape (R4); (v) the opposite-open hedge path (R3/D2); (vi) the
timeout (R5). Rollout: R2.1/R4/R5 are gate-*narrowing* fixes for starved
fills — ship behind `RIP_CREEK_COLLAPSE_ONLY = True` (revert = today's
behavior) with a 7-day **would-fill/would-defer twin log** (the
own-conclusions pattern) so the loosening is priced before it is trusted.

---

## 7. A/B WIRING — SHIPPED (2026-12-09, the CEO's greedy directive)

The tunable decision space is now an A/B test instead of one-time calls.
**Everything reuses the pre-existing machinery** (`ab_optimizer.py`,
`hermes_ab_utils.py`, `position_manager`'s close-path upsert, the 10-min
evolution step) — nothing new was built.

**The registry** (`config/ab_tests.json`, runtime dir like `pending_orders`):
test `rung_fill_governor`, top-level `enabled: true` (it was absent — the
engine returned `{}` for every lookup before), four arms:

| arm | params | what it tests |
|---|---|---|
| `v0_control` | proximity, no escape-bypass, z-cooloff 0 | **today's exact behavior — the revert path** |
| `v1_collapse_only` | `creek_mode=collapse_only` | gate (b) requires the RSI-collapse signature (the 64,603 evidence) — proximity alone never defers |
| `v2_escape_bypass` | `escape_bypass=true`, `z_cooloff_min=30` | the straight-line escape proof beats (b)+(z); the z-wait is bounded |
| `v3_takeoff` | both + `cont_escape` + `stuck_timeout_h=6` | the full R2/R4/R5 package |

**The chain:** the monitor's gate site draws the arm via
`get_cached_ab_variant('rung_fill_governor', direction)` → the params drive
`_rip_climax_defer` (the mode / the escape-bypass / the cool-off clock,
stamped `z_defer_ts` in the rung's state) → the deciding arm rides the order
dict (`_ab_arm`) → the exec passes **both** `--experiment
rung_fill_governor:<vid>` (the column position_manager parses on close →
`ab_results` upsert + `record_ab_outcome`) and `--exp-metadata-json`
(the `_exp_metadata` provenance). The evolution loop reads the config's
tests → the greedy (PnL%-primary kill, `MIN_TRADES_EVOLVE=15`) prunes and
spawns over time. **Verified:** the assignment returns real arms, the cmd
carries both stamps (driven round-trip test), 12/12 rip-climax (the
control parity, the collapse_only takeoff, the collapse safety, the
escape bypass + its no-proof guard, the cool-off clock in/expired/none).

**Decision split per the CEO's directive** ("for variables that have a
couple of options we should be A/B testing"):
- **Now arms (the data decides):** D1 (`same_dir_losing`: defer vs add —
  carried on future spawned arms), D3 (the cool-off: 0/15/30/60 via
  `z_cooloff_min`), D5 (the timeout: 3/6/12 via `stuck_timeout_h`), and the
  R2 dims (the creek mode, the escape-bypass, the continuation escape).
- **Still CEO calls (doctrine/risk, not tunable):** D2 (the opposite-open
  hedge override of no-netting) and D4 (the exposure/heat cap). `v3_takeoff`
  does NOT flip D1/D2 — the standing winner-gate and no-netting doctrines
  stay in force until the CEO rules.

**Measurement caveat (honest):** the A/B objective = the FILLS' pnl. A
starved fill has no outcome row, so the arms that fill more get more
samples and the control's starvation is invisible to `ab_results` — the
starvation cost is priced OUTSIDE the test by the R6 defer-tally (the
would-fill counterfactual replay, reviewed with the S1 2026-12-11 decision).

**The symmetric evidence (the short side):** the short 50,000
(`btc-auto-ladder-1796820182`) — crossed ~19:00 on 12-09, `first_break`
19:09, **escape-qualified at 0.88% past its trigger** (≥0.5%), then
`z-tier STRONG_NEG` deferred it every minute 19:19→19:33+ while price fell
to 49,590 (~410pts of missed edge, still armed). The mirror image of the
long-side starvation: both directions starved behind the same gates; the
escape-bypass arm (`v2`/`v3`) is the fix under test for exactly this.

**Commits:** `9e008bfa` (the gate indirection + the arm stamp),
`8c556198` (`--experiment` + the round-trip test). Runtime registry:
`config/ab_tests.json` (uncommitted, like `pending_orders`).
