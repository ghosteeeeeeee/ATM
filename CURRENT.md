# CURRENT — brain_auditor run #365 (2026-12-10 20:45 UTC)

## READINESS
- **2 rows = ONE HL BTC SHORT stack → HOLD** · chop protocol manage-only (15m LONG_BIAS vs 4h SHORT_BIAS disagree + vol LOW + flips 18/25) · trail-family first · **size 0.25x file truth** (`data/vacation_size_reduce.json`, R2 tier, floors $11)
- session lock **ABSENT** · CEO_PROTECTED intact · hermes_constants **EMPTY git diff** · db healthy
- checkpoint_registry **0 pending** (14 all done) · portfolio label "critical" = last-20 streak (12/20), NOT exposure

### OPEN (2 PG rows = ONE Hyperliquid position — verified via clearinghouseState #364)
| id | coin | dir | signal | entry | px | SL | TP | hrs | note |
|----|------|-----|--------|-------|----|----|----|-----|------|
| 17372 | BTC | SHORT | ai-trader-auto | 48361.8 | ~47512 (+1.76%) | 48086.69 ratcheted (locks +0.57%) | 47538 | 18 | leader; structure-governed, TP/maxhold/stale SUPPRESSED by design |
| 17375 | BTC | SHORT | ai-trader-auto | 48361.8 | (same HL pos) | same | 46583 | 11 | stack add row — NOW DEDUPED by watchdog fix |

- steer-001 "Over-exposed 2 trades" **FIXED AT SOURCE this run** (dedupe in `collect_open_trades`)

## WINDOWS (PG fresh 20:30Z) — `pnl_usdt` is GROSS
| window | n | WR | gross |
|---|---|---|---|
| 24h | 9 | 44.4% | -0.40 |
| 7d | 133 | 48.9% | -1.21 |
| 14d | 249 | 54.2% | -1.18 |
| 30d | 515 | 53.0% | -1.53 |

- **7d arm split: armed 75T 84.0% +5.21 vs never 58T 3.4% -6.42** — mandate intact
- 7d losers: 64T, 51 never-armed, avg mfe 0.235 = chop cohort
- 48h autopsy (adverse-first, selfcheck rc=0): n=15 = 0/12/3 NEVER → wrong-side refuted again

## RUN #365 HEADLINE — WATCHDOG FALSE-EXPOSURE STEER FIXED AT ROOT
- **BUG FIX:** `trade_watchdog.collect_open_trades` counted PG rows as positions → permanent false URGENT "Over-exposed to BTC: 2 trades" on every HL stack + duplicate stale steers. Fixed: dedupe (coin, direction, entry_price), keep oldest row (leader). **Live verify: 2→1 rows, cluster steers [], stale = single 19h leader steer.** py_compile OK, unit self-check PASS. Logged to changes_log.
- **Watchdog pattern alerts all adjudicated:**
  1. r2v2-long3 RSI ceiling → **REJECTED-WITH-DATA** (full-band: 55-70 = 14T -0.79 is the bleed, not 70-75 = 5T -0.18; ceiling change n=8, kills 4 winners/3 losers = +0.11; monitor 12-20 holds)
  2. warrior-sr-confirm+ → **MONITOR registered** `monitor-warrior-chop-neverarmed` due 12-24 (n=11<20, no RSI separator, chop never-armed class, pre-registered bars)
  3. pump-chain+ → kill RATIFIED pending T ack (two-key); 0 opens since
- **AMPLIFY 0 NEW (stated):** same 7 cells as #363 all claimed/CEO/below +0.25 bar; why-not entry `amplify-weekly-why-not-2026-12-10` open; Flip-KPI 0 (last met #321)

## JOINS (all refreshed this run)
- **contrarian 20:31Z (MANDATE):** overall flip **47.7% n=5344** = blanket DO-NOT · pump-chain- 60.1% per-signal · rider chi2 p=1.4e-59 HETEROGENEOUS
- **floor_admit 16:49Z:** n=3622 PASS n-bar, 30d same-sign FAIL → READY-VERDICT-FAIL, CLOSED reconfirmed
- **shadow_trader 20:31-43Z:** pm_trail **+35,207** vs hard_max **-47,514** = trail-or-nothing · best block PUMP-CHAIN-RSI-MAX-LONG (37%/-0.21) · WRONG-SIDE table EMPTY
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED = **3/6 answerable, all 3 refreshed**

## LAST-RUN VERIFY #364
- LONG_BIAS_ABOVE_SHADOW: code present (`signal_compactor:3566-3584`), flag True (`constants:3049`), 0 WOULD-BLOCK lines yet = condition (LONG + token4h LONG_BIAS + BTC ABOVE) not met in 3.5h — healthy, first read 12-17
- #364 side-find (watchdog exposure dedupe) → **CLOSED this run**

## QUEUE
- **12-11**: amplify-grindbreakout-short-knife-exempt
- **12-12**: maker pilot + prearm-20m + exitstack leg2 + jup-clonehunt + slope4h FORMAL READ + r2v2 cross-check
- **12-14**: amplify-rider-extreme-clonehunt
- **12-15**: long-mix-recheck + feevictim + pcplus-extreme + atp-normal + mfe-giveback + pc-kill matched-window CF
- **12-16**: amplify-bbsqueeze-high-long-cell-watch
- **12-17**: jup-trail-atr-arm-shadow formal eval + long-bias-above-shadow FIRST READ
- **12-20**: r2v2-long3 EXTREME monitor deadline
- **12-24**: monitor-warrior-chop-neverarmed (NEW this run)
- **STANDING**: session_brain topic-index repair (6th run) · floor_admit join producer timer · shadow-eval distinct-id state file · win_capture producer missing

## CEO OWED
pump-chain+ T-ack (two-key) · static boost INERT (combo_weights precedence 63/67) · slippage BUILD #1 OVERDUE · NET-KPI
