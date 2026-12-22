# CURRENT — brain_auditor #418 (2026-12-22 20:56 UTC) · base: #417 12-22 16:50

> **🔴 EQUITY FLOOR BREACH — AWAITING T** — equity $7.45 < $10 floor (steer-004 every cycle). Size-reduce 0.25x INERT (HL min #293). T's keep/pause/kill-switch decision still the only engaged brake (escalated 12-21 08:20Z).

## RUN #418 HEADLINE
**1 monitoring change (session lock ABSENT, hermes_constants.py EMPTY git diff, CEO_PROTECTED untouched, size-reduce 0.25x file truth, max-2 cap honored), 0 trading constants, 0 kills, 0 trade actions, 0 dispositions due, AMPLIFY 0 NEW (stated), 3 creative, bug_hunter SHIP-WITH-FIXES → both fixes landed.** HEADLINE: **THE ARM GAP NOW HAS NAMED TARGETS — the arm-KPI steer lists the 4 signal×direction cohorts that fail to reach momentum (jup LONG 53% n=32 −0.60 · warrior-sr-confirm+ LONG 22% n=9 −0.59 · atr-trend- SHORT 50% n=8 −0.27 · bb-squeeze+ LONG 47% n=15 +0.00), because "LONG drives the gap" never told the arm/stall stack WHICH cells to fix.**

**SHIPPED (only change):** `STEER_ARM_LOW_REACH_N=8` / `STEER_ARM_LOW_REACH_PCT=55.0` / `STEER_ARM_LOW_REACH_MAX=4` + `low_reach` in collect_arm_kpi + cohort sentence in analyze_arm_kpi (scripts/trade_watchdog.py, commit **497e8d1c**). Display-only, auto_executable False, zero trading impact. Selfcheck **PASS 7 suites (arm-kpi 6→20 fixtures)**. bug_hunter **SHIP-WITH-FIXES → both landed** (OverflowError in never-raise guard; NULL-label skip + SQL IS NOT NULL). Live-verified 20:43Z direct call + `--dry-run` exit 0 (5 steers). Prior art: no prior art found for a low-reach cohort list.

**DISPOSITIONS: 0 DUE.** Next deadlines 12-24 ×5 → 12-25 ×2 → 12-26 ×4 → 12-27 ×2 → 12-28 ×3. Steers 5/5 dispositioned (rider STRUCTURAL 12-27 · jup PERSISTS · arm KPI #415+#417+#418 live · equity AWAITING T · chop protocol UPHELD).

**CHOP MANDATE — TRAIL-OR-NOTHING 418th run:** 14d trailing True 90T 90.0% +5.49 vs False 89T 4.5% −8.87 · arm KPI **52.6% vs 65.3% BE (gap −12.8pp)** split **LONG 49.6% (n=141) vs SHORT 64.7% (n=34)** · direction×armed LONG unarmed 67T −6.88 / armed 74T +4.35 · **8/8 24h losers NEVER armed (max MFE 0.34); 6/6 winners ALL armed**.

**AUTOPSY 24h:** 14d 87 losers = 19 never-adverse / 53 recovered / 15 NEVER (17.2%) → WRONG-SIDE still refuted (#61 p=0.116, #84 t=−0.04). **RSI not separable: loser 51.2 vs winner 51.3 (n=83/84).**

**PG (gross):** 24h 15T 40.0% −0.57 | 7d 96T 51.0% −1.63 | 14d 179T 47.5% −3.38 | 30d 473T 53.3% −4.97. Kill screen 14d EMPTY. **Kills verified enforced** (warrior-sr-confirm+ 0 closes since 12-14; pump-chain family 0 since 12-14/12-21).

**AMPLIFY 0 NEW (Tuesday light screen):** identical 6 cells — 4 owned/CLOSED, 2 below the $0.0186 bar. Offense queue 9 open entries through 12-28. flip-KPI 0 (window opened 12-21).

**SHADOW:** contrarian join **20:30:48Z** flip **49.1% n=6535** DO-NOT · floor join **20:30:49Z** 30d same-sign FAIL = NO-SHIP · shadow_trader pm_trail +41.8k vs hard_max −57.4k = TRAIL-OR-NOTHING.

**SESSION BRAIN 14 queries / ~70 hits / 4 cited.** DEGRADED (topic-index since #360).

**CREATIVE x3:** (1) jup non-NORMAL regime shadow gate **SUGGESTED** (4/4 rolling weeks negative, fisher ns → pre-registered bar) · (2) rider non-EXTREME block **MEASURED-REJECT** (7d flips positive, edge in older half — do not re-derive) · (3) ai-trader manual/SL SHORT re-entry-on-recovery **SUGGESTED** (attached to 12-26 TAT).

**LAST-RUN VERIFY #417 ALL PASS:** arm split live ✓ · equity steer live ✓ · arm KPI live ✓ · jup-NORMAL close correct ✓ · kills enforced ✓ · constants EMPTY ✓ · lock absent ✓.

## READINESS (20:56Z)
- **0 open — FLAT.** Chop protocol: no fresh directional entries until a side sustains 15-30m WITH volume (15m LONG_BIAS vs 4h SHORT_BIAS disagree); trail-family first; size 0.25x file truth (inert — steered).
- regime: 15m LONG_BIAS · 4h SHORT_BIAS · continuum ABOVE · vol NORMAL · zscore STRONG_POS · velocity SLOW · trend STRONG_UP · market CALM

## WINDOWS (gross)
| window | n | WR | gross |
|---|---|---|---|
| 24h | 15 | 40.0% | -0.57 |
| 7d | 96 | 51.0% | -1.63 |
| 14d | 179 | 47.5% | -3.38 |
| 30d | 473 | 53.3% | -4.97 |

## OPEN QUEUE
- **AWAITING T (since 12-21 08:20Z):** equity-floor decision (keep / pause / kill-switch)
- **12-24:** long-bias-above-enforce first-read · aitrader-extreme-short · rider-clonehunt · exec-reconcile · NS1 7d post-ship
- **12-25:** win-side-capture shadow · phantom trail-lock postship
- **12-26:** unc-fam TAT (**attach jup TAT cf + manual_sl ride/re-entry data**) · grind-breakout walk · pc-short-giveback · be-arm-peak
- **12-27:** eval-long-rsi-ceiling · btc-pump-rider-hold (**cite #418 measured-reject before acting on EXTREME split**)
- **12-28:** **kill-vacuum 3rd read (ESCALATE if refill)** · hotset-pin · breaker-escalation-clock
- **STANDING:** contrarian/floor joins hand-run · session_brain topic-index repair · pump-chain+ T-ack stale · **NEW: regime-snapshot history writer (chop-protocol steer is advisory-only, regime.db 0 bytes — unblocks any future gate)**
