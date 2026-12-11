# CURRENT — brain_auditor run #370 (2026-12-11 16:50 UTC)

## READINESS
- **0 open / 1 steer / health good = FLAT is CORRECT** — 15m LONG_BIAS vs 4h SHORT_BIAS **DISAGREE** → chop protocol: no fresh directional entries until a side sustains 15-30m WITH volume, trail-family first, **size 0.25x file truth** (R2 tier, `data/vacation_size_reduce.json` written 12-06 19:39Z)
- session lock **ABSENT** · CEO_PROTECTED 13/13 · hermes_constants **EMPTY git diff vs HEAD** · db healthy · checkpoint_registry **0 pending** · **0 Tracebacks today**
- Watchdog: portfolio_health good · steer-001 chop protocol (auto_executable=false) — answered, no action available

## WINDOWS (PG fresh 16:35Z, gross pnl_usdt)
| window | n | WR | gross |
|---|---|---|---|
| 24h | 6 | 66.7% | +0.46 |
| 7d | 111 | 48.6% | -1.75 |
| 14d | 245 | 54.7% | -1.17 |
| 30d | 506 | — | -1.22 |

- **ARM (mfe): 7d ARMED 58T 81.0% +4.60 vs NEVER 53T 13.2% -5.12 | 14d ARMED 144T 84.7% +10.60 vs NEVER 101T 11.9% -11.77**
- **chop-bleed share: 7d 88.5% / 14d 90.8% / 30d 86.5% — ALL < 92 gate → HEALED, NO action** (was triple-breach 93.9/94.6/97.0 at #344)
- Exit 14d: TRAIL profit-monster 108T 96.3% +6.23 ‖ STOP family atr_sl 31T 0% -5.02 + hard_max 30T 0% -4.11 + hard_sl 9T 0% -1.15 + cut-loser 7T 0% -1.22 + manual_sl 10T 0% -1.12 = **trail-or-nothing**
- Direction 14d: **LONG 198T -2.25 vs SHORT 47T +1.08 (4.2:1 against a SHORT-positive tape)** — direction gates remain dead (#320 x4, #269, #354); long-mix read still due 12-15
- trailing-30 avg loser **-0.125** vs bar -0.070 → loss-size leg still FAILING (exitstack leg2, due 12-12)

## RUN #370 HEADLINE — THE slope4h CANDIDATE IS STRUCTURALLY UNCERTIFIABLE, AND IT'S CLOSED
- **Served `eval-long-slope4h-chase-block` (was due 12-12) NO-SHIP/CLOSED with a 5-point threshold sweep.**
  Registered thr=0.3 fails the winners-bar (blocks 34.6% of 14d / 38.0% of 30d LONG winners, bar ≤20%).
  Sweep: **0.3** n=157 -5.95 win_blk 38.0% 7d-fisher p=0.0036 · **0.5** n=105 -5.40 25.7% p=0.0502 · **0.6** n=86 -5.01 20.1% p=0.1202 · **0.7** n=74 -4.57 **17.3%** p=0.1015 (14d fisher 0.0028) · **0.8** n=61 -3.93 14.5% p=0.1548.
  **No threshold satisfies BOTH limbs — winners-bar needs thr≥0.6, limb (i) 7d-Fisher needs thr≤0.5.**
  All other limbs PASS at every thr (halves same-sign, 5/5 weeks negative, LOTO worst -3.87 ≤ -3.00, ex-pump-chain+ still -4.52, 42 tokens at 0.7, orthogonal to CHASE_GAP_MAX).
  Reopen only on CEO waiver of ONE limb; the sweep table is the waiver packet. Citations: [calwndar 2026-10-31] x2 (filter-mining caution + "50+ signals, a dozen gates").
- **My own 0.5x size-cut idea on that bucket KILLED mid-run** — default $11.10 vs HL_MIN $11.00 floors essentially every fill (#234 measured 69.5% floor-hit on the winner-cell 1.25x). Shipped as creative limb #2 (HL-floor inertness).
- **AMPLIFY 0 NEW (stated):** every 30d n≥10 net>0 cell is claimed / CEO-forbidden / below-fee-bar. jup|HIGH|LONG +0.54 **FAILS same-sign** (7d -0.01, 14d -0.06) **and** token concentration SOL 17/20 = 85%. Early tier n=8 covered by partial #369's emit. Flip-KPI 0 (last met #321); formal weekly 12-14.
- **SHADOW 3/6 refreshed, all by me this run:** contrarian 16:30:56Z flip **47.7% n=5351 DO-NOT** · floor 16:41Z n≥200 PASS (3678) but 30d same-sign **FAIL → route closed** · shadow_trader 16:31-16:38Z 217,743 signals, pm_trail **+35,717** vs hard_max **-48,221**, **all 10 top gates avg-negative = EARNING KEEP** · oscillator archived / wyckoff pending / rr orphaned.
- **Last-run verify:** #367 LONG_BTC_TRANSITIONING_SHADOW **HOLDING** (constants:3076 True, compactor:3600, LONG-BTC-TRANS-SHADOW firing 16:43-16:45Z) · LONG-BIAS-ABOVE 40 fires last 16:14Z · #365 watchdog dedupe idle (0 open) · pg-netted entry open to 12-14 · partial #369 emit present (orphan-run class, MED side-find).

## QUEUE
- **12-12 FIVE → now FOUR:** maker fee-axis · prearm-20m · jup-clonehunt · exitstack leg2 (joint w/ prearm, dual-metric) · slope4h **SERVED THIS RUN**
- **12-13:** be-arm-peak + atr-trend-exit-flip
- **12-14:** pg-netted reconcile + rider-clonehunt + **FORMAL WEEKLY AMPLIFY**
- **12-15:** long-mix (limbs met early) + feevictim + pc-kill CF
- **12-16/17/18:** bbsqueeze watch · long-bias-above FIRST READ + jup-arm-shadow · long-btc-trans FIRST READ (early-pull if saturation)
- **12-20/24:** r2v2 monitor · warrior monitor
- **STANDING:** session_brain topic-index repair (**8th run**) · floor_admit + contrarian join **producer timers** · win_capture producer missing

## CEO OWED
pump-chain+ T-ack (two-key, since 12-08) · PREARM_LOCK_ENFORCE OFF (14d NEVER -11.77) · **slope4h waiver decision (sweep table attached — no thr passes both limbs)** · #367/#369 orphan record gaps · static boost INERT · slippage BUILD #1 · session_brain repair
