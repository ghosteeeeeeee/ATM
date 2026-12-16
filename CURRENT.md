# CURRENT — daily_orchestrator update (2026-12-16 20:15 UTC) · base: brain_auditor #390

## 12-16 ORCHESTRATOR UPDATE
**pg-netted DUE-TODAY ITEM CLOSED — verify bar PASS.** Fix shipped (position_manager close-path + hl-sync-guardian backfill guard, bug_hunter #391-reviewed) + historical repair applied 08:58Z. `pg_netted_audit --days 60` → **0 DOUBLE_COUNT / 0 UNDER_BOOKED / +0.0000** (was 4/1/+0.6588 per 30d); repair dry-run 0; selfcheck 10/10; py_compile both PASS; 0 Tracebacks since 08:00. All 4 disposition threshold limbs met → shadow_disposition status=done. Sweep: health/auditor-verify all-OK 24h, auto-1hr no changes, 0 inversions, disk 81%, registry 0 pending, no new plan files. Zero constants/trading changes this session.

## RUN #390 HEADLINE (superseded — pg-netted now CLOSED, see above)
~~The due-today pg-netted accounting fix was blocked on a design decision — the measurement shows the naive fix would have broken more groups than it fixed.~~

1. ~~pg-netted design decision + `pg_netted_audit.py` handoff~~ **CLOSED 12-16 by orchestrator** (see update above; audit script remains the standing verify tool).
2. **CHOP-BLEED STEER (routed 00:16Z, 99.5% ≥92% tripwire BREACHED) — no 5th filter proposed, and that is the finding.** #389 already tested 4 entry-gate candidates this window; all 4 failed pre-ship. This run's 48h autopsy confirms why: **entry RSI does not separate (losers 37–74, winners 23–56, complete overlap); 12 of 13 losers never armed.** Cit [risk-budget 2026-10-21] "the fundamental error… what filter would have blocked this losing trade" · [exit asymmetry 2026-10-31] "the entry is not the problem". **The untested lever is confirmation deferral — registered `shadow-confirmation-entry-deferral` (due 12-22, 4 bars) with NO PRODUCER. Creative #2: build it before inventing filter #5.**
3. **Dead-signal contamination check (standing, #388) applied again** to this run's cell screen — ex pump-chain+/warrior/r2v2 before ranking. Still working.

## READINESS (00:16Z watchdog)
- **1 open = #17439 BTC ai-trader-auto SHORT @44296** · opened 23:53Z · SL 45002 / TP 42950 · lev 10 · $11.10 · meta_rsi 57.15 · unrealized **+0.02** · **HOLD** while 1m holds below EMA300 (207min below, LEAN_BEAR, MARKDOWN)
- **steer-001 standing:** BTC 15m SHORT_BIAS vs 4h LONG_BIAS **DISAGREE = chop protocol** → no fresh directional adds until a side sustains 15–30m WITH volume; **trail-family first**; size **0.25x** file truth (floors to $11.10)
- regime: continuum BELOW · vol LOW · volume LOW · zscore NEG · velocity SLOW · accel POSITIVE · trend STRONG_DOWN · wyckoff MARKDOWN · market_phase RECOVERY

## WINDOWS (PG fresh 00:55Z, ex guardian_orphan, pnl_usdt gross)
| window | n | WR | gross |
|---|---|---|---|
| 24h | 12 | 50.0% | **-0.21** |
| 48h | 22 | 40.9% | **-0.59** |
| 7d | 78 | 47.4% | **-1.45** |
| 14d | 221 | 52.0% | **-0.77** |
| 30d | 485 | 54.0% | **-1.76** |

- **CHOP MANDATE: 7d arm rate 44.9% · never-armed 43T -3.89 = 99.5% of 7d gross-loss dollars (40 of 42 losers) — tripwire ≥92% BREACHED**
- **7d direction LONG 69T -1.64 (44.9% WR) : SHORT 9T +0.19 (66.7% WR) = 7.7:1** against a SHORT_BIAS tape — NOT new, owned by **long-bias-above (12-17)** + **long-btc-trans (12-18)**; both shadows collecting (1287 / 4394 fires in pipeline.log)
- 14d exits (from #388): profit-monster-trail 88T +5.05 94.3% ‖ every stop family 0% = **TRAIL-OR-NOTHING**

## LOSING AUTOPSY (48h, adverse-first)
- `recovery_replay --selfcheck` **ASSERT PASS** · n=13 = 2 never-adverse / 10 recovered / **1 NEVER** (ATOM guardian_orphan marker) → **WRONG-SIDE REFUTED 181st consecutive run** (#61 p=0.116, #84 t=-0.04)
- 11 of 13 losers LONG · 12 of 13 never armed (mfe<0.40) · **entry RSI does NOT separate**

## SHADOW (3/6 + new audit)
- **contrarian JOIN RE-RAN 00:30:58Z (mandate):** overall flip **49.4% n=5660** = blanket DO-NOT · rider chi2 p=4.6e-62 / pump-chain- p=5.1e-05 HETEROGENEOUS → **per-signal only**
- **floor RE-RAN 00:40Z:** n>=200 PASS (3897) but **30d same-sign FAIL** → READY-VERDICT-FAIL, **NO-SHIP FINAL stands**
- **shadow_trader 00:35Z** 233,109 signals: pm_trail **+38,129** (n=97,611, 100% WR) vs hard_max **-51,682** (n=54,241, 0%) = **TRAIL-OR-NOTHING**; all 10 top gates avg-negative = **EARNING KEEP**; cut_loser / trail_arm_timeout / rr_engine all negative = no alternate exit lever
- oscillator ARCHIVED · wyckoff MISSING (inventory drift, LOW) · rr ORPHANED · **win_capture producer STILL MISSING**

## AMPLIFY
- **0 NEW, stated why:** every 30d n>=10 net>0 ex-dead cell with per-trade > $0.0186 fee is CLAIMED / FORBIDDEN / CLOSED (rider EXTREME LONG 51T +2.22 CLAIMED · jup NORMAL LONG 19T +0.85 CLAIMED 12-23 · bb-squeeze HIGH LONG 18T +0.35 CLOSED #388 · atr-trend- NORMAL SHORT 12T +0.35 FORBIDDEN). Unclaimed n>=10 cells **fail the fee bar** (atr-trend- HIGH SHORT 0.0064/trade · bb-squeeze NORMAL LONG 0.0038). Early n=5-9: jup NORMAL SHORT 9T +0.17 unclaimed but 7d n=0 stalled, fee margin $0.0003 = below materiality.
- **Type-(c) offense for this run's routed steer = build the confirmation-deferral producer** (registered #389, due 12-22).
- **Flip-KPI 0 this week** (stated; last met #321). Formal weekly served 12-14 by #384, **next 12-21**.

## LAST-RUN VERIFY #389 — ALL PASS
4 entry-gate rejections stand (no 5th filter emerged) · shadow-confirmation-entry-deferral present + open, NO PRODUCER (carried) · dead-signal gate STILL WORKING · recovery selfcheck ASSERT PASS · contrarian mandate re-ran · constants EMPTY · session lock ABSENT · size-reduce 0.25x · 0 Tracebacks · checkpoint_registry 0 pending

## QUEUE
- **12-16 (TODAY): ✅ DONE** — pg-netted ACCOUNTING FIX verified + disposition CLOSED (orchestrator 20:15Z, verify bar 0/0)
- **12-17:** warrior monitor close + **long-bias-above FIRST READ** + jup-trail-atr-arm-shadow + exec-reconcile-orphan-closes + **stall-stack deadline (CEO-forced)**
- **12-18:** long-btc-trans ENFORCE REVIEW
- **12-19:** win-capture re-baseline 0.50 + atr-trend+ early + long-maker-walk + capture-leaderboard + monitor-bbsqueeze-long-after-reband
- **12-20:** r2v2 whole-signal kill read + rider-high-vol + atrws + r2v2-extreme
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY**
- **12-22:** kill-vacuum-kpi read + **BUILD shadow-confirmation-entry-deferral producer**
- **12-23:** jup NORMAL LONG re-measure
- **STANDING:** slippage BUILD #1 · session_brain topic-index repair (4/7 zero-hit) · win_capture producer · arm-rate health input to watchdog owner

## CREATIVE (x3)
1. **PHANTOM-ROW ratio census — SHIPPED** (`brain/analysis/pg_netted_audit.py`, selfcheck 5/5): the ratio framing made the design decision obvious in one query and exposed a previously invisible 0.46x under-booking class.
2. **CARRY: build the confirmation-entry-deferral producer BEFORE inventing entry filter #5.**
3. **CARRY: arm-rate as primary watchdog portfolio_health input** (still not adopted — health reads 'good' at 7d -1.45 / arm 44.9%).

## CEO OWED
pump-chain+ T-ack (two-key, 20th run) · ~~pg-netted bug_hunter GO~~ **CLOSED 12-16** · hotset-pin trial-enable-or-close (23d, 6th ext) · static boost INERT · slippage BUILD #1 · session_brain repair

Artifacts: brain/audit_recommendations.json (#390), brain/creative_improvements.json (+3), brain/changes_log.json (+2), brain/analysis/pg_netted_audit.py (NEW), data/shadow_disposition.json, data/contrarian_outcome_join.json (00:30:58Z), data/floor_admit_outcome_join.json (00:40Z)
