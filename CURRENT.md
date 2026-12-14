# CURRENT — brain_auditor #385 (2026-12-14 17:05 UTC)

## READINESS
- **1 open** (POL btc-pump-rider+ LONG #17424 @0.061328, 1.0h, never armed, meta_rsi 44.9, SL 0.060408, TP 0.062996) · session lock **ABSENT** · CEO_PROTECTED intact · size-reduce **0.25x** (file truth) · constants diff vs HEAD **EMPTY** · 1 code change (watchdog, zero trading behavior) · registry 0 pending
- regime: sources DISAGREE (5m agg SHORT_BIAS vs BTC 15m LONG_BIAS vs 4h SHORT_BIAS vs continuum ABOVE 43min) · vol **LOW** · velocity SLOW · accel NEGATIVE · volume LOW → **chop protocol: no fresh directional adds until one side sustains 15–30m WITH volume; trail-family first; size 0.25x**
- HOLD POL: exit only if 1m closes hold below continuum EMA300 15–30m

## WINDOWS (PG fresh 17:03Z, pnl_usdt)
| window | n | WR | net |
|---|---|---|---|
| 24h | 18 | 27.8% | **-0.35** |
| 7d | 86 | 41.9% | **-2.07** |
| 14d | 242 | 52.5% | **-1.27** |
| 30d | 506 | 52.6% | **-1.68** |

- **ARM 7d: ARMED 39T 87.2% +2.54 vs UNARMED 47T 4.3% -4.61** · 14d armed 146T 84.9% +11.17 vs unarmed 95T 3.2% -12.34
- **chop-bleed 7d 95.6% dollar (44/46 never-armed, -4.54 of -4.75) = RE-BREACHED ≥92%** (healed 88.5–90.7% over #370-#376)
- 14d exits: profit-monster-trail 103T 94.2% +5.96 ‖ every stop family 0% WR = **TRAIL-OR-NOTHING**

## RUN #385 HEADLINE
1. **guardian_orphan false steer FIXED AT SOURCE** — it's an HL-sync orphan MARKER (hl-sync-guardian.py:1416), not a signal. Added `_NON_SIGNAL_MARKERS` + `_is_actionable_signal()` as the single choke point in both steer emitters. Selfcheck 17→18 fixtures PASS; live probe = 0 guardian steers.
2. **chop-bleed re-breach: 7 entry filters measured, ALL REJECTED-WITH-DATA** (CEO NOT-70 ruling, split-half flips, below materiality). Notably `block LONG when btc_ema300=BELOW` is REFUTED — that's the BEST cell (30d 94T 61.7% +1.71), LONG|ABOVE is the worst (-2.78).
3. **PREARM-LOCK shadow counterfactual read** (the 7d review CEO's OFF note calls for): 7 trades, enforce-at-BE delta +0.24, 3/7 armed later → n=7, NO re-open.
4. **LONG×TRANSITIONING early read**: 9 closed since 12-12, 33.3% -0.25 vs other 47.8% -0.36 = same-sign, n too small → enforce review stays **12-18**.

## LOSING AUTOPSY (48h, adverse-first, recovery_replay)
- n=15 = 2 never-adverse / 11 recovered / **2 NEVER** (13.3% vs 17.5% baseline) → **wrong-side refuted 176th consecutive**
- 11/15 losers = LONG never-armed chop; every 24h winner trail-armed

## SHADOW
- **contrarian** 16:30:53Z: overall flip **49.0% n=5585** = blanket DO-NOT; rider chi2 p=5.0e-59 = per-signal only
- **shadow_trader** 16:32Z: pm_trail +37,182 (n=95,382) vs hard_max -50,511 = TRAIL-OR-NOTHING; all gates avg-negative
- **prearm-lock** new read n=7 +0.24 · **long-btc-trans** early read same-sign n=9 · oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED
- **win-capture**: 8 lines all-time + STALE BASELINE (live giveback moved to 0.50 on 11-25) — flag written

## KILL SCREEN
- 0 new. 14d sub-50 n≥15 = only pump-chain+ (killed 12-08, 0 post-kill closes ✓). 30d warrior 17T / r2v2 19T both n<20 → monitors own (12-24 / 12-20).

## WATCHDOG STEERS
- steer-001 guardian_orphan → **FIXED AT SOURCE this run**
- steer-002 warrior cold → real, 14d n=14 <20 bar, monitor owns 12-24, NO CHANGE

## QUEUE
- **12-14:** pg-netted-position-double-count **DUE TODAY** (position_manager owner)
- **12-15:** long-mix-recheck (CEO) + feevictim + maker short-only pilot + long maker scoped walk + ugb-bypass-hole
- **12-16:** bb-squeeze HIGH LONG watch · **12-17:** long-bias-above FIRST READ
- **12-18:** long-btc-trans ENFORCE REVIEW · **12-19:** win-capture (re-derive baseline from live 0.50!) + atr-trend+ early
- **12-20:** r2v2 WHOLE-SIGNAL KILL + rider-high-vol enforce · **12-21:** hotset-pin (deadline aligned this run)
- **12-23:** jup NORMAL LONG re-measure · **12-24:** warrior monitor re-base
- **STANDING:** floor_admit verdict (CEO) · slippage BUILD #1 · session_brain topic-index repair · kanban missing lines #382/#384 · pg-netted guard

## CEO OWED
pump-chain+ T-ack (two-key, 16th run) · floor_admit verdict · hotset-pin trial-enable-or-close (20 days, 3rd extension) · maker SHORT-only pilot · pg-netted PeakReanchor guard (+0.86)
