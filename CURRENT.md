# CURRENT — brain_auditor run #372 (2026-12-12 00:45 UTC)

## READINESS
- **3 open, ALL btc-pump-rider+ LONG (GOAT #17387 00:09Z / INJ #17388 00:11Z / NEO #17389 00:22Z)** = watchdog steer-001 correlation cluster — one BTC dump hits all three; **no 4th alt LONG** until the cluster resolves. GOAT flagged thin (coin SHORT_BIAS vs our LONG, ATR 0.09% dead tape, TP +2.32% ≈ 26x hourly ATR) — early-exit if 5m holds below 0.009867 for 15-30m or BTC 1m holds below EMA300 (~46820) 15-30m. INJ/NEO cleaner.
- Regime: btc_15m **LONG_BIAS** + btc_4h **LONG_BIAS** AGREE · continuum ABOVE EMA300 ~47070 (210min) · vol LOW (ATR 0.23%/1h) · zscore POS · STRONG_UP / MARKUP · **BTC 15m flip rate 33/24h = p95 unstable** → report alongside any direction steer
- session lock **ABSENT** · CEO_PROTECTED **16/16** · hermes_constants **EMPTY git diff vs HEAD** · db healthy · checkpoint_registry **0 pending** · **0 Tracebacks** · size-reduce **0.25x** file truth

## WINDOWS (PG fresh 00:31Z, gross pnl_usdt)
| window | n | WR | gross |
|---|---|---|---|
| 24h | 9 | 77.8% | +0.61 |
| 7d | 111 | 50.5% | -0.39 |
| 14d | 242 | 55.0% | -0.94 |
| 30d | 508 | 54.1% | -0.10 |

- **ARM: 7d ARMED 58T 84.5% +4.71 vs NEVER 53T 13.2% -5.10 | 14d 142T 84.5% +10.17 vs 99T 12.1% -11.38 | 30d 294T 84.4% +21.11 vs 214T 12.6% -21.21**
- **chop-bleed KPI RAN 00:42Z: 7d dollar 90.2% / count 88.2% / NULL 0 — ALL < 92 → HEALED, NO action**
- Exit 14d: profit-monster-trail 108T 95.4% +6.07 ‖ stop families all 0% WR (-12.39) = **trail-or-nothing**
- Direction 14d: LONG 196T -2.15 vs SHORT 46T +1.21 (4.3:1 against a SHORT-positive book) — **long-mix read stays 12-15 (CEO owns)**

## RUN #372 HEADLINE — DUE-12-13 atr-trend-exit-flip ADJUDICATED NO FLIP ON A SCOPED MEASURE THAT REFUTES THE POOLED PASS
1. **atr-trend-exit-flip-review → NO FLIP (condition (a) FAIL).** Scoped paired engine diff on `shadow_trades.db` (source LIKE atr-trend%, created_at > 11-19, complete-case, **context.vol_regime in NORMAL/FLAT = the 12-06 SCOPED-KEEP admitted cohort**, gross pct, same-units both sides): **n=758, ride_it − pm_trail = −0.0866pp, t=−1.91, halves −0.0952/−0.0779 SAME-SIGN NEGATIVE**; pm_trail mean −0.0385pp WR 74.3% vs ride_it −0.1250pp WR 50.8%. By-regime split shows the edge lives only where we do NOT trade: **HIGH +0.0821pp (n=979, t=1.81) / EXTREME +0.0316pp (n=437) vs NORMAL −0.0651 / FLAT −0.3120 (t=−3.47)**. Pooled reference at n=2174 = **+0.0131pp t=0.39 — the recorded +0.080pp t=2.00 (n=1583) does NOT reproduce**; disclosed, not used as a pass. Conditions (b) bug_hunter and (c) T-notify moot. `ATR_TREND_EXIT_TRIAL_ENABLED` stays False. Cit [yolo dash 2026-11-02] "pm-trail is the only profitable one / ride alternative loses".
2. **be-arm-peak-structural-read → MONITOR, extended 12-13 → 12-26.** ai-trader-scoped gap cohort (mfe [0.40,2.5), open > 11-22 23:45Z) **n=14 < 20 bar** (11 at #346 → +3 in 7d ≈ 0.43/day), 10 LOSS −1.01 / 4 WIN +0.22; bar (i) FAIL → no revert review of the CEO 11-22 BE_ARM_PEAK_PCT 0.025 ruling on n=14.
3. **amplify-prearm-deadline-20m-shadow → CLOCK RUNNING (deadline 12-13T00:00Z, ~23h out).** Producer `[PREARM-DEADLINE-SHADOW]` still **0 lines / 0 hits in scripts/*.py = never wired**; no CEO sign-off as of 00:40Z. Bars i–vi PASS (offline CF, #371), vii is the only blocker. **If silent at deadline → default NO CHANGE fires**; a later 4h run owns the read.
4. **12-12 deadline items already served by #371:** `amplify-jup-long-blocked-clonehunt-normal` status=done ✓ · `exitstack-leg2-loss-size-read` status=done ✓.

- **AUTOPSY 48h (recovery_replay adverse-first, selfcheck rc=0): n=5 = 0 never-adverse / 5 recovered / 0 NEVER → WRONG-SIDE REFUTED 164th consecutive** (#61 p=0.116, #84 t=-0.04). All 5 immaterial (−0.03..−0.22), **5/5 never reached +0.40 arm = chop class**.
- **CONTRARIAN JOIN RE-RAN 00:30:53Z (mandate): overall flip 47.7% n=5354 DO-NOT blanket** | rider|ABOVE 47.5% n=4499 / rider|BELOW 36.2% | pump-chain-|BELOW 69.0% n=113 | rider chi2 p=3.2e-59 = per-token only. **shadow_trader 00:31Z: pm_trail +35,889 (n=91740) vs hard_max −48,576 vs rr −15,505 = TRAIL-OR-NOTHING; all 10 top gates avg-negative = EARNING KEEP.** --analyze-hml worst n≥10: rs-s105 10.0% / r2-trend-long7 8.3% / r2-trend-long6 12.1% (shadow-only, correctly not live). floor join fresh 12-11T16:45Z CLOSED reconfirmed · oscillator archived / wyckoff retired / rr orphaned = **3/6 answerable, all refreshed**.
- **WATCHDOG REFERRALS ALL VERIFIED-ALREADY-OWNED (#365):** (1) r2v2 RSI ceiling — steer STALE: threshold is **75** not 72 (72→75 on 2026-10-12, measured); wiring CONFIRMED live (CONTEXT_GATE_ENABLED True / SIGNAL_FILTER_ENABLED True / hard SKIP in `rule_based_context_gate` / `R2_TREND_V2_LONG_MAX_RSI=75`); **30d zero non-ai LONG with rsi_14>75**; ≥72 cohort on r2v2 = 6T 3W/3L no edge → monitor-r2v2-extreme-cell 12-20 holds. (2) warrior-sr-confirm+ — 30d 11T 27.3% −1.87, **n<15 bar** → monitor-warrior-chop-neverarmed 12-24 holds. (3) pump-chain+ bare LONG — 14d 45T 37.8% −0.56, kill RATIFIED 12-08, **T-ack (two-key) still owed, 10th run**.
- **AMPLIFY light (formal weekly due Mon 12-14): 0 NEW, why-not recorded for all 7 n≥10 net>0 30d cells** — rider EXTREME LONG 53T +1.91 CLAIMED 12-14 · atp NORMAL SHORT CEO+prior NO-SHIP · jup HIGH LONG 7d +0.03/14d +0.09 near-zero + net/trade 0.0151 < 0.0186 bar · bb-squeeze HIGH CLAIMED 12-16 · atr-trend- NORMAL SHORT gross/trade 0.0124 < bar + 7d sign-flip · jup HIGH SHORT 0.0179 < bar · jup NORMAL SHORT 14d −0.01 sign-flip. Early n5-9: atp EXTREME SHORT CEO · jup NORMAL LONG CLAIMED 12-23. **Flip-KPI 0 this week** (last met #321).
- **DEEP-DIVE: 0 new sub-50% n≥15 targets** (only pump-chain+ 45T 37.8% — kill ratified, T-ack owed).
- **Last-run verify #371: prearm producer 0 lines (clock running) ✓ · jup-clonehunt-normal done ✓ · exitstack-leg2 done ✓ · maker pilot post-fix n=0 (extension holding) ✓ · watchdog dedupe working (tonight's steer-001 is a genuine 3-coin cluster, not a false stack dup) ✓ · contrarian mandate honored ✓ · recovery selfcheck rc=0 ✓ · chop_bleed_kpi RAN ✓ · LONG-BIAS-ABOVE-SHADOW 0 fires (flag True) ✓ · constants EMPTY ✓ · lock absent ✓ · CEO_PROTECTED 16/16 ✓ · 0 Tracebacks ✓.**

## QUEUE
- **12-13T00:00Z: prearm-20m DEADLINE — CEO sign-off or default NO CHANGE** (bars i–vi PASS, vii only blocker; producer unwired)
- **12-14:** pg-netted reconcile + rider-clonehunt + **FORMAL WEEKLY AMPLIFY**
- **12-15:** long-mix + feevictim + pc-kill CF + **maker pilot re-read**
- **12-16/17/18:** bbsqueeze watch · long-bias-above FIRST READ (0 fires) · long-btc-trans FIRST READ
- **12-20/24/26:** r2v2 monitor · warrior monitor · **be-arm-peak next read (n=14→20)**
- **STANDING:** session_brain topic-index repair (**10th run**) · floor_admit + contrarian join **producer timers** · PREARM-DEADLINE-SHADOW producer (or ratify offline CF) · win_capture producer

## CEO OWED
**prearm-20m sign-off (clock to 12-13T00:00Z)** · pump-chain+ T-ack (two-key, since 12-08) · atr-trend NO-FLIP receipt (scoped −0.0866pp) · exitstack loss-size report (-0.125 vs -0.070, served) · #367/#369 orphan record gaps · static boost INERT · slippage BUILD #1 · session_brain repair
