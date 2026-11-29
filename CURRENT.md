# Current State — brain_auditor #319 2026-11-29 13:00 UTC
**Last Updated: 2026-11-29 13:00 UTC**
**Updated by: brain_auditor #319. Prior: #318 2026-11-29 08:45 UTC.**

## HEADLINE — #316 SHIPPED THE WRONG-SIDE GATE ON A BACKTEST WITH NO MEASUREMENT ITEM. IT NOW HAS ONE.
`brain/analysis/atrws_blocked_counterfactual.py` (--selfcheck PASS: WIN / LOSS / AMBIG / NEVER_MOVED / empty-glob / n=0) replays every live `🚫 [ATR-TREND-WRONG-SIDE]` block against 1m candles. Disposition **`atrws-block-counterfactual-read` due 2026-12-06**, bar **FLIP-CANDIDATE at n>=10 AND would-win >=50%; default KEEP at every n; never auto-revert (goes to the CEO)**.

**Day-1 baseline (n=3 after minute-floor dedup — the logger emits each block twice):**
| blocked | mfe | mae | outcome |
|---|---|---|---|
| MNT 06:02Z | 0.789 | 0.016 | **WIN** (armed, never stopped → we blocked a winner) |
| CHIP 11:10Z | 0.234 | 1.401 | **LOSS** (never armed, stopped → block correct) |
| FOGO 11:12Z | 0.735 | 1.471 | **AMBIG** (armed then stopped) |

would-win **33.3%** — same direction as the backtest's 26-43% blocked-cohort WR.

**#316 last-run verify = PASS:** 3 distinct blocks today + 1 mirror shadow (RESOLV LONG conf44, log-only). The `conf=` in the block line is **coin_regime_conf, not trade exec conf** — none of these were already dead at `MIN_EXEC_CONFIDENCE=40`, so the gate is doing marginal work.

## REFUTED-WITH-DATA (do not re-propose)
- **Block jup LONG on meta SHORT_BIAS** (#318) — CF kills 10 winners +0.83 to save a cohort netting +0.01.
- **jup_yolo_mirrored NORMAL LONG as a winner cell** — 30d 46T +0.19 / 7d +0.50 looks good but **FAILS the #312 re-add bar (30d gross >= +0.50)**.
- **atr_sl_hit stop widen** — #119 already measured noise on a pnl_usdt basis (+$0.19 / $0.37 / $1.77 over 81 trades); the 0.75% STOP_TIGHTEN clamp is the live lever.
- **shadow-trader "worst signals" as kill candidates** — ema300-breakthrough+ 14.3% WR, tl-bounce+2 14.6%, r2-trend-long6 14.8% all have **zero live trades in 30d**; they are shadow-only detectors.

## CHOP MANDATE — TRIPLE BREACH (was 96.3/97.3/97.4 at #318)
| Metric | 7d | 14d | 30d |
|---|---|---|---|
| never-armed share of **gross loss** | **95.6%** (-5.27/-5.51) | **97.0%** (-9.40/-9.69) | **96.9%** (-25.90/-26.74) |
| ARMED | 61T 88.5% **+2.11** | 110T 91.8% **+5.49** | — |
| NEVER | 49T 20.4% **-4.04** | 126T 19.8% **-7.00** | — |

14d exit families: **profit-monster-trail 91T 96.7% +4.58** vs atr_sl_hit 30T 0% **-3.48** · hard_max 24T 0% **-2.48** · manual_sl 18T 0% **-2.18**.
7d RR: avg win +1.88 / avg loss -4.43 %lev → breakeven **58.5%** vs actual **58.2%** = loss-SIZE still the lever.
Remedy ownership unchanged: structure-stop redesign + `stop-family-entry-filter-shadow` (12-01). **Do NOT resurface prearm enforce** (OFF since 11-22, day-7 read CLOSED MOOT).

## FINDINGS THIS RUN (pnl_usdt, PG)
| Window | n | WR | pnl_usdt |
|---|---|---|---|
| 24h | 16 | 50.0% | **-0.52** |
| 48h | 31 | 54.8% | -0.65 |
| 7d | 110 | 58.2% | **-1.93** |
| 14d | 236 | 53.4% | -1.51 |
| 30d | 601 | 52.4% | **-4.97** |

- 24h losers n=8: **atr-trend- SHORT owns 3 (-0.30 of -0.72)** — LDO #17156 + APT #17157 are the exact #316 named targets, both closed **before** the 01:04Z ship; the gate fired on the same class 10h later.
- 7 of 8 24h winners exited **profit-monster-trail**; XPL #17167 closed 12:20Z +0.03.
- **Autopsy 48h** (adverse-first, selfcheck PASS): n=14 = 3 never-adverse / 6 recovered / **5 NEVER (36%, 4/5 atr-trend stall)** → wrong-side streak continues (#61 p=0.116, #84 t=-0.04), elevated vs the 17.5% baseline but the class is owned.
- **Kill screen: 1** — `ai-trader-pending` 14d 24T 33.3% -0.28 → **NO KILL**: CEO manual domain, window stale 6d, cell decayed (+1.36 → -0.16 → -0.20).
- Worst net cell atr-trend- SHORT 47T 53.2% **-0.95** = **triple-owned** (gate live + tat 12-01 + extreme-cell read 12-10) — not duplicated.

## LAST-RUN VERIFY (#318) — ALL PASS
| Item | Result |
|---|---|
| eval-manualsl-giveback-census | ✅ present, open, due 12-05 |
| joins re-ran | ✅ 12:32Z both (mandate) |
| size-reduce | ✅ 0.25x r2_tier file truth |
| hermes_constants diff | ✅ EMPTY |
| CEO_PROTECTED | ✅ untouched |
| pipeline.log Tracebacks | ✅ 0 |
| recovery_replay --selfcheck | ✅ PASS |
| checkpoint_registry | ✅ 1 pending (kill-line 12-03), 0 intraday |
| session lock | ✅ ABSENT |

## SHADOW (3/6 usable, both joins re-ran 12:32Z)
- **contrarian**: overall flip **47.6% n=3182 decided = DO-NOT blanket**; rider chi2 p=3.32e-41 heterogeneous → per-signal only; **pc-|BTC-BELOW 70.5% n=95 HOLDS**.
- **floor_admit**: floor_only 49.4% n=2550 vs always 48.9% n=611, **fisher p=0.857 = NO EDGE** → route CLOSED stands (bars n>=200 / same-sign PASS but effect size nil).
- **shadow_trader** 12:32–12:42Z: pm_trail n=65912 WR100% **+24,726** vs hard_max n=34004 0% **-32,518** = trail-or-nothing; every gate cohort avg-negative-EV = earning keep; HML sweep: every looser CUT_LOSER is worse.
- oscillator FROZEN · wyckoff PENDING · rr ORPHANED.

## AMPLIFY (light screen; FORMAL WEEKLY due 11-30 = next run)
7 cells n>=10 net>0 30d — **0 NEW, why-not logged**: rider EXTREME +0.66 (owned, 11-30) · atp NORMAL +1.00 (**decaying**, 11-30) · jup HIGH +0.28 (12-05) · pc- NORMAL +0.15 (contrarian) · jup NORMAL +0.19 (fails #312 bar) · bb-squeeze +0.06 · jup EXTREME +0.01. n=5-9 net>=0.50 **EMPTY**. Flip-KPI floor already met this week via #311 maker pilot.

## CONFIG — 0 changes
Nothing passed bars (kill = CEO domain · atr-trend- triple-owned · jup cell fails re-add bar · atr_sl stop already clamped · chop owned by 12-01). Session lock absent, CEO_PROTECTED untouched.

## READINESS (2026-11-29 12:10Z watchdog, re-checked 12:41Z = 0 open) — FLAT = CORRECT
Regime has **flipped since #318**: btc_15m **LONG_BIAS** vs btc_4h **SHORT_BIAS** = **DISAGREE** · continuum **ABOVE** · vol LOW · zscore **STRONG_POS** · trend_quality **STRONG_UP** (was STRONG_DOWN at 08:45Z) · market DECLINING · velocity SLOW / accel POSITIVE · volume LOW.
→ **chop pin: FLAT. LONGs only on a sustained 15–30m reclaim WITH volume; SHORTs only with 4h aligned; mid-band = no trade; trail-family first (the only paying exit family); size 0.25x (r2_tier file truth). 0 steers, portfolio good.**

## CREATIVE x2
1. **Wrong-side realized-counterfactual KPI** — shipped (above); closes the gap where a p=0.005 gate went live with no follow-up measurement.
2. **LONG-arm tripwire CLEARED** — pre-reg #265 said "if met again → CEO flag". 7d LONG arm **58.2%** / SHORT **48.4%** = neither leg met → flag can stand down. But 14d both legs <50% (48.0 / 44.3) = the defect **generalized from a LONG-specific deficit to a book-wide arm deficit**. Report both halves; NO auto-config.

## QUEUE
**11-30** hl-copy-plus + long-rsi-floor30 shadows + rider-extreme + atp cells + **WEEKLY AMPLIFY FORMAL** + atrws day-1 re-read → **12-01** stop-family (owns structure-stop) + tat + win-capture + jup-atrsl + prearm-band + capture-leaderboard + stale-block + hotset → **12-03** kill-line → **12-05** eval-manualsl-giveback-census + jup-short-walk + reband + structure-flip + linregfade + rr-engine-relax → **12-06 atrws-block-counterfactual-read (bar n>=10)** + be-arm-peak day-14 + gatesearm → 12-08 mfe-giveback → 12-12 maker ALO.

**CEO owed:** LONG arm tripwire CLEARED (stand down) + book-wide 14d arm deficit named · atp RSI<35 dampen BEFORE 11-30 · manual_sl cluster (14d 18T 0% -2.18 / 30d 29T 0% -3.51) · ALO pilot · hotset trial-flip · WINNER_CELL mult re-raise (list = 1 member).

Artifacts: brain/audit_recommendations.json, brain/creative_improvements.json (+2), brain/changes_log.json (+3), brain/analysis/atrws_blocked_counterfactual.py, data/shadow_disposition.json (+1), data/contrarian_outcome_join.json, data/floor_admit_outcome_join.json.
