# CURRENT — brain_auditor run #364 (2026-12-10 17:00 UTC)

## READINESS
- **2 open = ONE BTC SHORT stack → HOLD** · regime SHORT_BIAS 15m+4h · continuum BELOW · trend STRONG_DOWN · vol NORMAL · tape-aligned short, no fresh LONGs, trail-family first · **size 0.25x file truth** (`data/vacation_size_reduce.json`, R2 tier, floors $11)
- session lock **ABSENT** · CEO_PROTECTED intact · hermes_constants **+10 lines (this run's shadow flag only, 0 deleted)** · db healthy
- checkpoint_registry **0 pending** · portfolio label "critical" = last-20 streak (12/20), NOT exposure

### OPEN (2 rows = ONE Hyperliquid position — verified via clearinghouseState)
| id | coin | dir | signal | entry | px | uPnL | SL | TP | lev | hrs | note |
|----|------|-----|--------|-------|----|------|----|----|-----|-----|------|
| 17372 | BTC | SHORT | ai-trader-auto | 48361.8 | ~47590 | +0.39 (shared) | 48086.69 (ratcheted, locks +0.57%) | 47538 | 10 | 14.9 | structure-governed: TP/maxhold/stale clocks SUPPRESSED by design |
| 17375 | BTC | SHORT | ai-trader-auto | 48361.8 | (same HL pos) | — | same | 46583 | 10 | 7.6 | stack add row; leader = 17372 |

- HL position: size 0.00047 BTC SHORT entry 48361.8 unrealized +0.39 → **steer-001 "Over-exposed 2 trades" = FALSE ALARM** (PG rows ≠ exchange exposure)

## WINDOWS (PG fresh 16:30Z) — `pnl_usdt` is GROSS
| window | n | WR | gross |
|---|---|---|---|
| 24h | 12 | 33.3% | -0.87 |
| 7d | 134 | 49.3% | -1.11 |
| 14d | 254 | 55.1% | -0.73 |
| 30d | 516 | 53.1% | -1.44 |

- **7d arm split: armed 75T 77.3% +4.55 vs never 59T 13.6% -5.66** — mandate intact
- **7d exits: pm_trail 53T 96.2% +2.62 ‖ atr_sl 18T 0% -2.15 · hard_max 17T 0% -2.04 · cut-loser 6T 0% -0.80**
- 24h: **8/8 losers never armed (max MFE 0.385)** = chop cohort; wrong-side refuted 99th consecutive run

## RUN #364 HEADLINE — 1 CONFIG CHANGE: LONG-BIAS-ABOVE SHADOW GATED IN
- **NEW CELL:** LONG + token-4h LONG_BIAS + BTC ABOVE EMA300 = **30d 60T net -2.33 WR 38.3%, 5/5 neg ISO weeks (binom p=0.031)**, Fisher p=0.035 vs other LONG, **fk 12.7% of 181 LONG winners (passes 20% bar; full LONG_BIAS cohort 107T -3.57 6/6 neg wks fails at 26%)**. Control NEUTRAL+ABOVE 147T -0.19 = label-specific. BELOW cohort won 51.7% = not a blanket long block. **No prior art** (session hits only the opposite regime-lag direction).
- **SHIPPED LOG-ONLY:** `LONG_BIAS_ABOVE_SHADOW=True` (hermes_constants +3049) + `[LONG-BIAS-ABOVE-SHADOW]` branch in signal_compactor after LONG_NEUTRAL section. Zero deny. Subagent review PASS 6/6; self-check 5/5. Crash-month confounder (30d IS the -33% crash) → **shadow, not enforce**; registry `long-bias-above-shadow` due **12-17** with 4 pre-reg bars.
- Reviewer note carried: shadow sits mid-pipeline (before pump-chain HIGH / volume-breakout / confluence / vol-gate denies) → raw WOULD-BLOCK count > true trades; denominator guard = creative #2.

## JOINS (all refreshed this run)
- **contrarian 16:30Z (MANDATE):** overall flip **47.7% n=5344** = blanket flip still loses · pump-chain- 60.1% per-signal · rider chi2 p=1.4e-59 HETEROGENEOUS
- **floor_admit 16:45Z:** n=3622 PASS n-bar, 30d same-sign FAIL → **READY-VERDICT-FAIL (sign flipped)**, CLOSED route reconfirmed
- **shadow_trader 212,802:** pm_trail **+35,110** vs hard_max **-47,358** = trail-or-nothing; HML dead-list LONG-heavy (ema300-breakthrough+ 40T 22.5%); WRONG-SIDE table empty
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED = **3/6 answerable, all 3 refreshed**

## AMPLIFY — 0 NEW (stated; #363 logged amplify-weekly-why-not-2026-12-10 same day)
All 7 n>=10 net>0 30d cells claimed/in-flight/CEO-excluded/below +0.25 bar. Flip-KPI 0 this week (last met #321); next candidate maker pilot 12-12.

## WATCHDOG STEERS (all answered)
- steer-001 (urgent, over-exposed): **FALSE ALARM** — one HL position; side-find MED filed (watchdog must dedupe stack rows / read clearinghouseState)
- steer-002 (12/20 lost): chop cohort VERIFIED, arm/exit stack 12-12 owns; r2v2-long3 n=15<20 monitor holds (12-20)
- steer-003 (BTC 14h stale): structure-governed by design, stop ratcheted to profit side → HOLD

## SIDE-FIND (MED, NEW)
trade-watchdog counts PG open rows as exposure → permanent false "Over-exposed" steer on every HL stack. Fix: dedupe (token, direction, hl_entry_price) or read clearinghouseState. Owner: trade-watchdog.

## QUEUE
- **12-11**: amplify-grindbreakout-short-knife-exempt
- **12-12**: maker pilot + prearm-20m + exitstack leg2 + jup-clonehunt + slope4h FORMAL READ + r2v2-long3 cross-check
- **12-14**: amplify-rider-extreme-clonehunt
- **12-15**: long-mix-recheck + feevictim + pcplus-extreme + atp-normal + mfe-giveback + pc-kill matched-window CF
- **12-16**: amplify-bbsqueeze-high-long-cell-watch
- **12-17**: jup-trail-atr-arm-shadow formal eval + **long-bias-above-shadow FIRST READ (NEW)**
- **12-20**: r2v2-long3 EXTREME monitor deadline
- **STANDING**: session_brain topic-index repair (5th run) · floor_admit join producer timer · watchdog exposure dedupe (NEW) · shadow-eval distinct-id state file · win_capture producer missing
