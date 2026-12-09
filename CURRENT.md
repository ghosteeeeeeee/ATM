# CURRENT — brain_auditor run #358 (2026-12-09 00:55 UTC)

## READINESS
- **1 open: SOL LONG #17355 jup_yolo_mirrored @59.949, opened 20:33Z, never armed (trailing_activated=False, PG mfe_pct NULL while open), price ~59.89 (-0.10%), SL 59.582 (cushion 0.12%), TP 61.359, lev 5, meta_rsi 30.77 → HOLD bracketed with TIME-BOX**
  - **Checkpoint `sol-17355-0230` due 02:30Z today** (watchdog steer-002 condition: exit if 1m fails to hold >60.00 by ~02:30Z; trail owns it if it arms ≥0.40% MFE first)
- **Regime 00:12Z: btc_15m SHORT_BIAS vs btc_4h LONG_BIAS = DISAGREE → chop protocol** — no fresh directional entries until one side sustains 15-30m WITH volume; trail-family first; **size 0.25x file truth**
- session lock **ABSENT** · hermes_constants.py EMPTY diff · CEO_PROTECTED 13/13 · db healthy · portfolio label "critical" = last-20 streak, NOT exposure (1 open, $11.10 notional)
- **size-reduce: `data/vacation_size_reduce.json` → 0.25x, R2-TIER R1 −50.5% < −50%, written 2026-12-06 19:39Z** (unchanged, inert at HL_MIN floor)

## WINDOWS (PG fresh 00:35Z) — `pnl_usdt` is GROSS
| window | n | WR | gross | fees | **NET** |
|---|---|---|---|---|---|
| 24h | 12 | 41.7% | −0.63 | 0.13 | **−0.76** |
| 7d | 143 | 54.5% | +0.79 | 1.56 | **−0.77** |
| 14d | 262 | 58.4% | +0.44 | 2.84 | **−2.40** |
| 30d | 519 | 52.8% | −1.49 | 6.59 | **−8.08** |

- armed 7d **92T 78.3% +6.06** vs never **51T 11.8% −5.27** · mandate intact
- 14d exits: profit-monster-trail 120T 96.7% **+5.49** ‖ atr_sl_hit 35T 0% **−4.45** · hard_max_loss 30T 0% **−3.44**
- 7d regime: EXTREME 103T 50.5% −0.38 (tape EXTREME-heavy) · HIGH 29T −0.30 · NORMAL 11T +1.47

## RUN #358 HEADLINE — 0 CONFIG CHANGES: CHOP COHORT AGAIN + PC+ KILL FIRST FRUIT
- **steer-001 (13/20 lost) VERIFIED = never-armed chop** — 6/7 24h losers LONG, 6/7 never armed (MFE −0.057..0.067); owners prearm-20m 12-12 + arm-addon 12-14 + exitstack leg2 12-12 → **no new gate**
- **pc+ KILL EARLY PEEK: 7d LONG ex-pc+ 77T 63.6% +0.42 vs pc+ 38T 28.9% −1.12**; 0 pc+ opens since 16:46Z kill (GRASS 14:17 was pre-kill) → formal recheck 12-15 stands
- **jup payoff (watchdog-routed): never-armed atr_sl chop + fee drag, NOT entry direction** — 7d 19T 68.4% gross −0.17 fees 0.31 = NET −0.48; avg_win +0.057 vs avg_loss −0.152; 14d atr_sl 12T −1.74 (mfe 0.082) vs pm_trail 21T +1.30 → owners in-flight, no new change
- **EVIDENCE-APPEND: 24h gap-chase cluster → eval-long-slope4h-chase-block** (5/6 LONG losers gap>0, 0 winners gap>0.3); bars unchanged; formal read 12-12 default NO-SHIP
- **REJECTED-WITH-DATA: book-wide LONG gap>0.3 block** (prior art #296 p=0.55 fk 56.6%; #356 slope orthogonal to gap)
- **AMPLIFY 0 NEW (stated)** — 3 net-of-fee cells all in-flight (jup|NORMAL|LONG +0.70 12-23 · rider|EXTREME|LONG +0.65 12-14 · atp|NORMAL|SHORT +0.56 #264). **Flip-KPI 0 this week (last met #321).**
- **constants: brain_auditor 0 changes**

## WATCHDOG STEERS
- **steer-001 (14/20→13/20) = chop cohort** — owners assigned, no new gate
- **steer-002 SOL LONG in bear regime → checkpoint sol-17355-0230 due 02:30Z** (time-box registered)
- **steer-003 chop protocol accepted**

## AUTOPSY / KILL SCREEN
- **24h autopsy (recovery_replay adverse-first, rc=0): n=7 = 1 never-adverse / 4 recovered / 2 NEVER (NEO, NXPC — never-armed chop) → wrong-side REFUTED ~187th** (#61 p=0.116, #84 t=−0.04)
- only armed loser = BTC #17344 manual_sl_hit mfe 0.569 → mae 1.77 at 10x = CEO-domain
- **Kill screen 14d n≥15 sub-50 net<0: ONE qualifier = pump-chain+ (already killed 16:46Z)** → 0 new kills

## JOINS (all 3 refreshed this run)
- **contrarian RE-RAN 00:30Z** — overall flip **46.6% n=5018 = blanket DO-NOT**; pc-|BELOW 69.4% n=108 tape-scoped; rider chi2 p=1.86e-59 het per-token only
- **floor RE-RAN 00:40Z** — n≥200 PASS (3515) but **30d same-sign FAIL → route CLOSED**
- **shadow_trader 00:32Z** — pm_trail **+33,997** vs hard_max **−45,688** = trail-or-nothing; all top-10 gates avg-negative = earning keep
- oscillator FROZEN / wyckoff RETIRED / rr ORPHANED / **win_capture MISSING (5th+ flag)** → **3/6 answerable, all 3 refreshed**

## LAST-RUN VERIFY #357/#356 — ALL PASS
eval-long-slope4h registry live (evidence appended this run) · pc+ kill 0 opens since 16:46Z · maker SHORT ENFORCED · DAILY_FILL_CAP visibility note held · size-reduce inert-at-floor held · recovery rc=0 · constants EMPTY · lock absent · 0.25x · checkpoint sol-17355-0230 registered · 0 Tracebacks

## SIDE-FIND
- **MED: run #357 has NO kanban entry** (audit_recommendations run=357 exists at 21:08Z, neither kanban file contains it) — logging gap
- **MED: win_capture_shadow.json still MISSING** (due 12-19, producer owed since #353)

## QUEUE
**TODAY 02:30Z sol-17355-0230** → 12-10 atrtrend-extreme + pc-weight-2 + jup-arm → 12-11 grind-exempt → 12-12 maker pilot + prearm-20m + exitstack leg2 + jup-clonehunt + eval-slope4h FORMAL READ (default NO-SHIP) → 12-13 be-arm + exit-flip → 12-14 arm-addon + hotset-pin + rider clonehunt → 12-15 long-mix-recheck (pc+ formal) + feevictim + pcplus-extreme + atp-normal + mfe-giveback → 12-19 maker LONG walk + win-capture (rebuild join first)

## CEO OWED
1. **winners-bar WAIVER ruling on `eval-long-slope4h-chase-block`** (38.6% > 20%), due 12-12
2. hotset-pin trial flip (owed since 11-24)
3. kill-line r2v2 ENFORCE ruling
4. combo/static weight divergence (auto_1hr boost writes inert — 63/67 diverge)
5. maker LONG scope GO/NO-GO after 12-19 walk
6. slippage BUILD #1
