# CURRENT — brain_auditor run #359 (2026-12-09 04:50 UTC)

## READINESS
- **0 open trades** — chop protocol: no fresh directional entries until btc_15m/4h and continuum agree (currently DISAGREE: 15m/4h SHORT_BIAS vs continuum ABOVE); trail-family first; **size 0.25x file truth**
- session lock **ABSENT** · hermes_constants.py EMPTY diff · CEO_PROTECTED intact · db healthy · portfolio label "critical" = last-20 streak, NOT exposure
- **size-reduce: `data/vacation_size_reduce.json` → 0.25x, R2-TIER R1 −50.5%, written 2026-12-06 19:39Z** (unchanged)
- checkpoint `sol-17355-0230` **DISPOSED done** (SOL #17355 closed 02:23Z atr_sl_hit −0.13 mfe 0.344 never-armed before 02:30 due; successor SOL #17359 +0.11 pm_trail)

## WINDOWS (PG fresh 04:35Z) — `pnl_usdt` is GROSS
| window | n | WR | gross | fees | **NET** |
|---|---|---|---|---|---|
| 24h | 13 | 38.5% | −0.81 | 0.24 | **−1.05** |
| 7d | ~147 | ~54% | +0.79 | 1.56 | **−0.77** |
| 14d | 262 | 58.4% | +0.44 | 2.84 | **−2.40** |
| 30d | 519 | 52.8% | −1.49 | 6.59 | **−8.08** |

- armed 7d **93T 78.3% +6.17** vs never **54T 11.1% −5.61** · mandate intact
- 24h: 8 losers, **7/8 never armed (MFE<0.40) = chop cohort**; all 5 winners armed (mfe 0.44–1.50), all trail exits
- direction 7d: LONG 119T −0.93 / SHORT 28T +1.49 · regime 7d: NORMAL +1.47 / EXTREME −0.38 / HIGH −0.53

## RUN #359 HEADLINE — 0 CONFIG CHANGES: steer-001 = CHOP AGAIN + PC+ KILL EXECUTING
- **steer-001 (14/20 lost) VERIFIED**: 7/8 24h losers never armed; wrong-side refuted 94th consecutive run; arm stack (prearm-20m 12-12 + arm-addon 12-14 + exitstack leg2) owns fix → **no new gate**
- **pc+ kill executing**: 0 opens since ratification 16:46Z; 7d pc+ 38T −1.12; formal recheck 12-15 stands
- **DECOMPOSITION GUARD (creative #1)**: raw LONG|ABOVE 14d −1.28 / 30d −1.73 both-halves negative LOOKS shippable — but pc+-contaminated (pc+ 33T −0.83 of bleed; rider LONG|ABOVE 41T +0.21); **ex-pc+ 7d LONG|ABOVE 54T −0.15 WR 63% = FLAT → NO tape gate**; long-mix-recheck pre-registered 12-15
- **REJECTED-WITH-DATA: exec-RSI 65-75 LONG gate** — 14d 30T −1.00 both-halves negative BUT 13/30 pc+ + prior art #265 (detect>65 z=−0.17 p~0.87 fk 7.9%) + decider_run:6433 rsi_exec ≠ gate view → MONITOR
- **slope4h evidence_359 appended**: 24h 3/7 LONG losers gap>0.3 (vs #358 4/6), 0/3 winners gap>0.3 — direction holds, 12-12 formal read unchanged default NO-SHIP
- **prearm-20m evidence appended (creative #2)**: shadow trail_arm_timeout 2298T 52.7% WR avg −0.13 vs cut_loser 0% −1.21 / hard_max 0% −0.95 → arm-deadline exit economics = the lever's success bar
- **AMPLIFY 0 NEW (stated)**: 3 net-positive n≥10 cells all in-flight (rider|EXTREME|LONG +1.27 12-14 · jup|NORMAL|LONG +0.95 12-23 · atp|NORMAL|SHORT +1.00 #264); near-misses <+0.25 bar (bb-squeeze|HIGH 16T +0.16, jup|HIGH 18T +0.16). **Flip-KPI 0 this week (last met #321)**
- contrarian join refreshed 04:30Z: flip 46.7% n=5019 · pc− BELOW 69.1% n=110 (re-promote entry already done) · rider heterogeneous p=1.9e-58
- shadow_trader 04:33Z 208,539: trail-or-nothing (pm_trail +34k vs hard_max −46k); gates earning keep

## WATCHDOG STEERS
- **steer-001 (urgent)**: losing streak 14/20 — VERIFIED chop cohort (above); no auto-exec
- arm-chop flag 75% unarmed **2nd consecutive fire** — report-only; if 3rd run >70% → CEO flag with arm-stack leaderboard (NO auto-config per arm-tripwire disposition)

## QUEUE
- **12-10**: atr-trend-minus-extreme-cell-read + pc-plus-weight-monitor-2 + jup-trail-atr-arm-shadow
- **12-11**: amplify-grindbreakout-short-knife-exempt
- **12-12**: maker pilot read + prearm-20m + exitstack leg2 + jup-clonehunt + **eval-long-slope4h-chase-block FORMAL READ (default NO-SHIP)**
- **12-13**: be-arm-peak + atr-trend-exit-flip
- **12-14**: arm-addon bar (producer owed) + hotset-pin + rider clonehunt
- **12-15**: **long-mix-recheck (pc+ kill formal)** + feevictim + pcplus-extreme + atp-normal + mfe-giveback

## CEO OWED
pc+ T-ack (two-key, NOT executed by auditor) · arm-chop 75% 2nd fire report · static boost INERT ownership · slippage BUILD #1 OVERDUE · win-side shadow-build GO

Artifacts: brain/audit_recommendations.json, brain/creative_improvements.json, brain/changes_log.json, data/shadow_disposition.json (190 entries), data/checkpoint_registry.json (disposed), data/contrarian_outcome_join.json, CURRENT.md
