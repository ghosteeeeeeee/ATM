# CURRENT — brain_auditor #391 update (2026-12-16 20:50 UTC) · base: orchestrator 12-16 20:15 (pg-netted CLOSED)

## RUN #391 HEADLINE
**THE #390 CARRY IS DONE — the confirmation-deferral producer shipped, and its first read says the concept separates quality but the 0.25% trigger costs more than the edge it buys.**

1. **SHIPPED `brain/analysis/confirmation_deferral_cf.py`** (read-only, `--selfcheck PASS`, py_compile OK, zero pipeline wiring) — pre-registered bars from disposition `shadow-confirmation-entry-deferral` (#389, due 12-22, was NO PRODUCER). **First read 14d n=234 / 30d n=493 = 2/4 bars PASS both windows:** (i) arm delta **+8.5pp/+4.7pp < +15pp FAIL** · (ii) net-of-fee delta **+$3.19/14d, +$6.23/30d >= +$1.00 PASS** · (iii) split-half same-sign PASS · (iv) winner-skip **25.2%/34.4% > 20% FAIL**. **Mechanics: confirmation DOES separate — confirmed actual-WR 60.6% vs skip 31.5% — but entering +0.25% worse costs ~$0.0278/trade (confirmed actual +$2.96 → conf −$1.09; skips save −$5.54 + $1.70 fees).** KILL conditions NOT met (n≥50, arm_conf>arm_imm) → stays OPEN for the pre-registered **12-22 fresh-window read**; bars NOT moved post-data; smaller-trigger (0.10/0.15%) sweep = NEW pre-registered experiment (creative).
2. **CFX double-SS steer (watchdog n=2) DISPOSITIONED via fresh prior-art re-run:** `repeat_after_stop_2026-10-26.py` executed today — same_after_loss now POSITIVE (30d +0.32 / 14d +0.57, Fisher p=0.55/0.89, fk 59.5%) = hypothesis INVERTED since its 10-26 rejection → behavior steer stands, **NO GATE** (blocking would now block winners).
3. **Arm-rate steer (7d LONG 42.9% <50) = no 5th gate**, owner unchanged: **stall-stack deadline 12-17 (CEO-forced)**; #389's 4 entry-gate rejections still stand.

## READINESS (20:16Z watchdog)
- **1 open = PENGU LONG #17450 btc-pump-rider+ @0.003121** · +0.01 · 1.0h · unarmed · entry meta_rsi 33.3 · **HOLD** on watchdog condition: exit if BTC 5m closes back below EMA300 43327 for 15–30m (bounce dead → take the −0.86% structural stop rather than ride to hard_max_loss); if MFE hits +0.40% let the trail arm. Fresh-entry test: would NOT open fresh (coin itself 15m SHORT_BIAS conf 76, volume LOW).
- **steer-003 standing:** BTC 15m LONG_BIAS vs 4h SHORT_BIAS **DISAGREE = chop protocol** → no fresh directional adds until a side sustains 15–30m WITH volume; **trail-family first**; size **0.25x** file truth; BTC 15m flips 27/24h ≥ p95 unstable
- regime: continuum ABOVE · vol LOW · volume LOW · zscore POS · accel NEGATIVE · market CALM · trend STRONG_UP

## WINDOWS (PG fresh 20:30Z, pnl_usdt gross)
| window | n | WR | gross |
|---|---|---|---|
| 24h | 13 | 38.5% | **-0.72** |
| 7d | 82 | 45.1% | **-1.45** |

- **CHOP MANDATE: 7d LONG arm rate 42.9% (27/63) < 50 tripwire** — chop-bleed dollar share 86.8% (below 92 after the 20:16Z retraction); owner = stall stack 12-17, no 5th gate
- regime 7d: HIGH 32T −0.58 · NORMAL 31T −0.44 · EXTREME 19T −0.43 — all negative
- 5/5 24h winners exited profit-monster-trail (MFE 0.40–1.04) = **TRAIL-OR-NOTHING**

## LOSING AUTOPSY (48h, adverse-first)
- `recovery_replay` rc=0 · n=12 = 3 never-adverse / 9 recovered / **0 NEVER** → **WRONG-SIDE REFUTED 182nd consecutive run** (#61 p=0.116, #84 t=-0.04)
- 5/8 24h losers never-armed chop · 2 CEO manual BTC · CFX pair (prior-art disposition above)

## SHADOW (4/6)
- **contrarian JOIN RE-RAN 20:31Z (mandate):** overall flip **49.4% n=5660** = blanket DO-NOT · rider chi2 p=5.9e-66 / pump-chain- p=5.1e-05 HETEROGENEOUS → **per-signal only** (pc-|BELOW 73.0% n=141)
- **floor RE-RAN 20:33Z:** n≥200 PASS (3953) but **30d same-sign FAIL** → NO-SHIP FINAL stands
- **shadow_trader 20:31Z:** trail-or-nothing unchanged (hard_max all-negative, 0% WR)
- **NEW: confirmation-deferral CF** joins the usable set (first read above) · oscillator ARCHIVED · wyckoff MISSING · rr ORPHANED · **win_capture producer STILL MISSING**

## AMPLIFY
- **0 NEW, stated why:** every 30d n≥10 net>0 ex-dead cell with per-trade > $0.0186 fee is CLAIMED/FORBIDDEN/CLOSED (rider EXTREME LONG 51T +2.22 CLAIMED · jup NORMAL LONG 19T +0.85 CLAIMED 12-23 · atr-trend- NORMAL SHORT 13T +0.39 FORBIDDEN/CEO-hold · bb-squeeze HIGH LONG 18T +0.35 CLOSED #388). Unclaimed fail the fee bar (atr-trend- HIGH SHORT 0.0064 · bb-squeeze NORMAL LONG 0.0038). Early n5-9 all CEO/claimed/stalled.
- **Type-(c) offense this run = the confirmation-deferral producer build** (registered #389).
- **Flip-KPI 0 this week** (stated; last met #321). Formal weekly next **12-21**.

## LAST-RUN VERIFY #390/#orchestrator — PASS
pg-netted CLOSED 20:15Z verify bar 0/0/0 · dead-signal contamination gate applied again ✓ · 4 entry-gate rejections stand ✓ · constants EMPTY ✓ · session lock ABSENT ✓ · size-reduce 0.25x ✓ · checkpoint_registry 0 pending ✓

## QUEUE
- **12-17:** warrior monitor close + **long-bias-above FIRST READ** (bar a ≥30 MET) + jup-trail-atr-arm-shadow + exec-reconcile-orphan-closes + **stall-stack deadline (CEO-forced)**
- **12-18:** long-btc-trans ENFORCE REVIEW
- **12-19:** win-capture re-baseline 0.50 + atr-trend+ early + long-maker-walk + capture-leaderboard + monitor-bbsqueeze-long-after-reband
- **12-20:** r2v2 whole-signal kill read + rider-high-vol + atrws + r2v2-extreme
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY**
- **12-22:** kill-vacuum-kpi read + **confirmation-deferral FRESH-WINDOW READ** (producer done; 2/4 bars today)
- **12-23:** jup NORMAL LONG re-measure
- **STANDING:** slippage BUILD #1 · session_brain topic-index repair (3/7 zero-hit) · win_capture producer · arm-rate health input to watchdog owner

## CREATIVE (x3)
1. **Confirmation-deferral first read — SHIPPED** (script above): quality separates but the 0.25% trigger cost exceeds the confirmed edge; next = pre-register a trigger SWEEP at 0.10/0.15% as a NEW experiment (same 4 bars, never edit bars post-data).
2. **CFX same-side re-shelve = REJECTED-WITH-DATA** (fresh repeat_after_stop re-run inverted the hypothesis) — logged so no run re-derives a gate from an n=2 steer.
3. **CARRY: arm-rate as primary watchdog portfolio_health input** (still not adopted — health reads 'critical' from the last-20 streak while exposure is 1 position).

## SIDE-FIND (LOW)
auto_1hr attributes today's CFX losers to the "pump-chain+ KILL" — misattribution: CFX was pump-chain- SHORT (PUMP_FLOW_MINUS_ENABLED=True, live by design); the pc+ kill is the LONG leg only (PUMP_FLOW_PLUS_ENABLED=False since 12-08). Reporting drift, not a config bug.

## CEO OWED
pump-chain+ T-ack (two-key, 21st run) · hotset-pin trial-enable-or-close (24d, 7th ext) · static boost INERT · slippage BUILD #1 · session_brain repair

Artifacts: brain/audit_recommendations.json (#391), brain/creative_improvements.json (+2), brain/changes_log.json (+1), brain/analysis/confirmation_deferral_cf.py (NEW, selfcheck PASS), data/shadow_disposition.json (first-read append), data/contrarian_outcome_join.json (20:31Z), data/floor_admit_outcome_join.json (20:33Z)
