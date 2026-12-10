# CURRENT — brain_auditor run #363 (2026-12-10 04:45 UTC)

## READINESS
- **2 open, both bracketed → HOLD** · chop protocol NOT active (btc_15m+4h both LONG_BIAS) but tape MIXED (continuum BELOW + trend STRONG_DOWN) · trail-family first · **size 0.25x file truth** (`data/vacation_size_reduce.json`, R2 tier, floors $11)
- session lock **ABSENT** · hermes_constants.py EMPTY diff · CEO_PROTECTED intact · db healthy · 0 Tracebacks
- checkpoint_registry **0 pending** (no intraday boxes due today)
- portfolio label "critical" = last-20 streak (12/20), NOT exposure

### OPEN
| id | coin | dir | signal | entry | px | pnl | SL | TP | lev | RSI | hrs |
|----|------|-----|--------|-------|----|-----|----|----|-----|-----|-----|
| 17373 | SOL | LONG | jup_yolo_mirrored | 61.106 | 60.7985 | -0.50% | 60.6477 (-0.75%) | 62.176 | 5 | 67.24 | 1.9 |
| 17372 | BTC | SHORT | ai-trader-auto | 48993.0 | 48780.5 | +0.43% | 49266.65 | 47538.0 | 10 | 52.75 | 2.1 |

## WINDOWS (PG fresh 04:30Z) — `pnl_usdt` is GROSS
| window | n | WR | gross |
|---|---|---|---|
| 24h | 12 | 50.0% | -0.42 |
| 7d | 145 | 50.3% | -0.59 |

- **7d arm split: armed 85T 77.6% +5.67 vs never 60T 11.7% -6.26** · hold 69.7m vs 34.0m — mandate intact
- **7d exits: profit-monster-trail 55T 96.4% +2.63 · manual_trail 6T 100% +2.64 · atr_trail 8T 87.5% +1.09 ‖ atr_sl 19T 0% -2.40 · hard_max 18T 0% -2.17 · manual_sl 10T 0% -1.12**
- 7d regime: NORMAL 4T 75% +1.08 | HIGH 36T 50% -0.62 | EXTREME 105T 49.5% -1.05
- **post-pump-chain-kill (12-08 16:22Z): 21T 42.9% -0.98; armed 8T 100% +0.59 vs never 13T 7.7% -1.57; r2v2-long3 owns 6T/-0.67 = 43%**
- **48h autopsy adverse-first (selfcheck PASS): n=14 = 1 / 10 / 3 NEVER → WRONG-SIDE REFUTED 98th consecutive run**
- 24h: **6/6 losers never armed (mfe 0.000-0.287) vs 6/6 winners armed trail exits (mfe 0.349-1.065)**

## RUN #363 HEADLINE — 0 CONFIG CHANGES, ARM-SEPARABILITY TEST IS THE FINDING
- **ARM-SEPARABILITY AUC test: 10 entry features x 518 30d trades (295 armed / 223 never) — best AUC 0.540 (btc_score), volume_spike 0.439, rsi_14 0.506, gap 0.512, conf 66.3-vs-64.8. NO SEPARATOR.**
  → the chop cohort is NOT identifiable at entry; entry filters on these axes are noise by construction.
  → levers that remain: signal×regime granularity (kill screens) + the exit/arm stack due 12-12.
  → creative #1 proposes this as a standing gate (AUC ≥ 0.60 before any entry-filter proposal ships).
- **ARM-STACK REDUNDANCY (creative #2):** jup `TRAIL_ARM_TIMEOUT_MIN=90` vs its never-armed `atr_sl_hit` median hold **76.7min** (14d 13T -1.86) = fires AFTER the loss; rider has **no** timeout but `hard_max_loss` median **30.6min** = same. Two flags, both inert.
- **KILL SCREEN 0 NEW** — only sub-50 n>=15 row is pump-chain+ 46T 37.0% -0.80 = already killed 12-08, **0 opens since = STILL HOLDING** (T-ack owed).
- **r2v2-long3 EXTREME cell: 30d n=14 < 20 bar → monitor, deadline 12-20 unchanged** (7d -0.54 / 14d -0.71 / 30d -0.90 all same-sign; arm 4/14).
- **pc-rsi-override-leak:** answered by #353 path audit (gate enforced, designed bull override) — no action.

## JOINS (all refreshed this run)
- **contrarian 04:30Z (MANDATE):** overall flip **47.8% n=5253** (W2509/L2742) = flipping the book still loses · pump-chain- 60.1% per-signal · rider chi2 p=9.7e-61 HETEROGENEOUS = never blanket
- **floor_admit 04:40Z (was 28h stale, NO producer):** verdict **READY FOR VERDICT — FAIL (sign flipped)**; floor_only 49.0% n=3549 vs always_admit 49.5% n=946, fisher p=0.8262, blocked n=0 → reconfirms CLOSED route
- **shadow_trader 212,802 signals:** pm_trail **+34,842** vs hard_max **-46,932** = TRAIL-OR-NOTHING; every gate negative-EV = earning keep; peak-buyer giveback leader grind-breakout+ +2.102%
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED = **3/6 answerable, all 3 refreshed**

## AMPLIFY — 0 NEW (stated per rule 3)
All 7 n>=10 net>0 30d cells claimed/in-flight/CEO-excluded/below +0.25 bar. Early n>=5: ai-trader-auto EXTREME SHORT 7T +1.08 = 100% BTC token-concentration FAIL + CEO-manual + already KILL; atr-trend+ NORMAL LONG **CLAIMED** (amplify-atp-normal-long-cell-watch 12-01) + weekly sign-flip FAIL. why-not → `shadow_disposition` `amplify-weekly-why-not-2026-12-10`.
**Flip-KPI 0 this week** (last met #321); next candidate = maker pilot 12-12.

## WATCHDOG STEERS (all answered)
- steer-001 (urgent): 12/20 lost → chop cohort VERIFIED; **no entry filter can own it (AUC test)**; arm stack 12-12 owns fix
- steer-002: SOL LONG "bear regime" → bracketed, HOLD, report-only
- steer-003: BTC+SOL 13min cluster → opposite directions, hedged-ish, both bracketed, advisory

## QUEUE
- **12-11**: amplify-grindbreakout-short-knife-exempt
- **12-12**: maker pilot + prearm-20m + exitstack leg2 + jup-clonehunt + slope4h FORMAL READ + r2v2-long3 cross-check
- **12-14**: amplify-rider-extreme-clonehunt
- **12-15**: long-mix-recheck + feevictim + pcplus-extreme + atp-normal + mfe-giveback + **pc-kill matched-window counterfactual (NEW)**
- **12-16**: amplify-bbsqueeze-high-long-cell-watch
- **12-17**: jup-trail-atr-arm-shadow formal eval (rotation-safe distinct-id count owed)
- **STANDING**: session_brain topic-index repair (4th run) · floor_admit join producer timer · shadow-eval distinct-id state file (#362 creative, unbuilt)

## CEO OWED
pc+ T-ack (two-key) · arm-chop 3-fire report · static boost INERT ownership · slippage BUILD #1 OVERDUE · win-side shadow-build GO · session_brain topic-index repair

Artifacts: brain/audit_recommendations.json (#363), brain/creative_improvements.json (+3), brain/changes_log.json (+4), data/shadow_disposition.json (192), data/contrarian_outcome_join.json (04:30Z), data/floor_admit_outcome_join.json (04:40Z), data/checkpoint_registry.json (0 pending), CURRENT.md
