# CURRENT — brain_auditor #404 update (2026-12-19 16:55 UTC) · base: #403 12-19 12:45

## RUN #404 HEADLINE
**0 trading-constant changes (session lock ABSENT, kill screen EMPTY, 5/5 measured candidates rejected, CEO_PROTECTED untouched, size-reduce 0.25x file truth), 0 ships, 0 trade actions, 1 AMPLIFY disposition append, 2 shadow joins refreshed, 6 OOS scripts committed.** HEADLINE: **EVERY CANDIDATE PASSED ITS 30d BAR AND FAILED ITS RECENT-WINDOW LEG — THE BLEED IS STILL NEVER-ARMED CHOP AND WE STILL DO NOT HAVE A SHIPPING FIX FOR IT.**

**Arm split 7d (PG 16:31Z):** ARMED 50T **+2.91 88.0%** (MFE 0.827) ‖ NEVER 46T **-3.98 4.3%** (MFE 0.257) = entire bleed. By regime never: NORMAL 18T -1.32 0% / HIGH 22T -2.00 / EXTREME 6T -0.66. Exits 7d: pm_trail 41T +2.33 95.1% (60m) ‖ atr_sl 19T -2.07 0% (79.5m) ‖ hard_max 10T -1.02 0% (51m) ‖ manual_sl 6T -0.45 = **TRAIL-OR-NOTHING**. 14d never-armed atr_sl_hit **65T -$9.29 @74.4m, MFE 0.235 = largest dollar bucket**.

**5 CANDIDATES MEASURED, ALL REJECTED (scripts + .out committed):**
1. **jup/vb TAT** `tat_jup_vb_candle_oos` — jup T90-base net +$0.39/30d fk 18.4% **FIRED=15<20 FAIL**; T45 fk 36.8% / T60 fk 21.1% (tighter = worse fk); vb cohort=0 (last trade 12-04 = **dead stream**) → KEEP SHADOW.
2. **STOP_TIGHTEN 0.75→0.50 (CAP050)** `stop_tighten_cap050_oos` — 22 shadow trades/7d, FIRED=9<20, net **+$0.06**, halves sign-flip → NO SHIP.
3. **BTC-rollover LONG guard** `btc_rollover_guard_oos` (the 24h SEI/XPL read: both rider LONGs 19min after the 22:00 BTC top, BTC -0.7%) — **14d PASS (+$1.07, fk 17.5%) but 30d OOS FAIL: +$0.21, halves -0.93/+1.14 sign-flip**; 0.25x → +$0.05/30d below materiality → NO SHIP.
4. **universal LONG TAT** `tat_universal_long_candle_oos` + `_detail_` — 30d T60 +$2.06/fired91/fk16.5% PASS but **7d T60 -$0.20 / T75 -$0.05 / T90 -$0.21 = NEGATIVE at every T**; warrior (killed 12-14) is the top per-signal contributor; contradicts standing verdict `hermes_constants.py:2186-2191` + the MFE-CUT kill ($9.90/30d cost) → NO SHIP.
5. **z_score_tier LONG block** `z_tier_long_block_oos` — **PRIOR ART caught by check-existing-implementations**: 30d z=high p=0.0166 but **14d p=0.0547≥0.05 → `zscore-long-gate-deadcode` limb (a) = window-noise**; z=low p=1.0000; superseded by `eval-long-z-midband-1-2` (NO-SHIP 12-01, p 0.033→0.137→0.346). Inert decider_run z-gate stays inert.

**AMPLIFY EMIT: `amplify-unc-fam-tat-decision`** (type (a), deadline **12-26**, default NO SHIP, zero code) — uncovered-family LONG TAT (no TAT coverage: rider/atr-trend+/continuum*/continuation+/r2v2/liq-hunt/ema300/hh-hl/warrior), n=206/30d. T60-varC **30d FIRED=29 +$1.57 fk 7.6% halves +1.36/+0.21 PASS** — but 7d +$0.11 halves FLIP, 14d +$0.21 n=14<20, and **warrior (killed) carries 39% of the edge (LOO-warrior +$0.95 < +$1.00 bar)**. Bars in the entry: 14d n>=20 same-sign AND 7d net>0 AND 30d LOO-warrior >= +$1.00 AND fk<20% all windows, else CLOSE. **WHY-NO-CELL:** all 6 n>=10 30d winner cells claimed/NO-SHIP; only early cell (ai-trader EXTREME SHORT 8T +0.56) claimed 12-24. **Flip-KPI 0 conversions; formal weekly due Mon 12-21.**

**AUTOPSY 24h/48h:** 6 losers = 4 never-armed chop LONGs + 2 givebacks (BANANA pump-chain- armed-then-ATR = bypass-class → CEO profit-lock; BTC ai-trader MFE 0.906 manual_trail giveback → CEO #3). recovery_replay adverse-first 48h (selfcheck PASS): n=13 = 5 never-adverse / 4 recovered / 4 NEVER → **WRONG-SIDE REFUTED 164th**. **NEW coverage gap:** BTC_TIMING_GUARD has branches only for pump-chain/pullback/open-skies/accel — **rider / atr-trend+ / jup have NO BTC-momentum entry guard**; fix failed 30d OOS → logged missing-implementation + monitor, NOT shipped.

**JOINS RE-RAN (mandate; neither has a producer):** contrarian 16:30:53Z flip **49.2% n=6403 = blanket DO-NOT** (was 49.1%/6361 = stable); pc- het p=5.5e-06 per-token only; tape BELOW 75.2% n=153. CONTRARIAN_LIVE False = **deliberate 11-13 #257 demote, not drift**. floor_admit 16:33Z: n=4105 but 30d same-sign FAIL → **READY FOR VERDICT**. shadow_trader 16:31Z: every gate cohort avg-negative = earning keep; pm_trail +40,356 vs hard_max -54,826; grind-breakout- 40T 90% +1.17.

**SESSION BRAIN 12 queries / 12 hits / 5 cited** — [signal analyst 2026-10-24] "chop kills them before they can run. The only thing saving LONG is PM Trail (90.5% WR, +$1.66)" · [exit asymmetry 2026-10-31] CHASE gap/z prior art.

**KILL SCREEN EMPTY of new kills** — pump-chain+ RATIFIED (silent 11d), warrior stale (all pre-kill 12-14), ai-trader SHORT n=11 -0.14 but auto_trader book SHORT 52T **+$3.141** = do NOT kill. guardian_orphan 5T all 12-13/12-14, none since = stale.

**CREATIVE x3:** (1) **add a 7d-leg veto to the standard 30d bars** — this run killed 3 candidates that all passed 30d and failed the recent window (same failure mode as 2026-10-08, one layer earlier); (2) carry #403 ARM-GAP `bypass=no_profit_layer` tag (log-only); (3) log `btc_15m_chg`/`btc_off_30m_high` read-only at signal time for rider/atr-trend/jup.

## READINESS (16:55Z)
- **0 open trades**, watchdog steers **EMPTY**, portfolio health **GOOD**
- regime: BTC 15m/4h **LONG_BIAS** / continuum AT / vol LOW / zscore STRONG_NEG / velocity SLOW / acceleration POSITIVE / wyckoff ACCUMULATION / market RECOVERY / **trend_quality STRONG_DOWN** / chop flag 152h (report-only)
- → **chop protocol: trail-family first; size 0.25x (file truth); no fresh directional entries until BTC resolves off the ema300 pin WITH volume**

## WINDOWS (PG 16:31Z, gross)
| window | n | WR | gross |
|---|---|---|---|
| 24h | 17 | 64.7% | +0.58 |
| 7d | 96 | 47.9% | -1.07 |
| 14d | 212 | 48.6% | -2.90 |
| 30d | 495 | 53.7% | -2.76 |

## KILL SCREEN / AMPLIFY
- Kill screen **EMPTY** — pump-chain+ LONG 21T 23.8% RATIFIED pending T-ack (31st); warrior 11T 18.2% = all pre-kill 12-14 stale; ai-trader SHORT do-NOT-kill (+$3.141 book)
- Amplify **1 EMIT:** `amplify-unc-fam-tat-decision` due **12-26** (type (a), zero code, default NO SHIP) · why-not: all 6 n>=10 cells claimed/NO-SHIP · Flip-KPI 0 · formal weekly **12-21**
- **OPEN from prior runs:** grind-breakout walk 12-26 · hotset-pin 12-21 · why-not 12-21 · jup NORMAL 12-23 · long-bias first-read 12-24

## QUEUE
- **12-20:** monitor-r2v2 · atrws (monitor-only)
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY** + flip-KPI + why-not
- **12-22:** kill-vacuum + confirmation-deferral BUILD + trigger-sweep + **ns1 GOAL DEADLINE** (12-19 checkpoint FAILED both bars)
- **12-23:** jup NORMAL re-measure (n=19→20 ETA) — ADVERSE default CLOSE
- **12-24:** long-bias-above first-read + aitrader-extreme-short + rider-clonehunt + exec-reconcile-orphan-closes
- **12-25:** phantom-allow post-ship · bbsqueeze clonehunt · win-side-capture
- **12-26:** be-arm-peak · grind-breakout walk · **amplify-unc-fam-tat-decision**
- **STANDING:** contrarian + floor joins have NO producer (re-run by hand) · session_brain hourly verify · pump-chain+ T-ack · floor_admit CEO ack

## CEO OWED
1. pump-chain+ T-ack (two-key, 31st run)
2. hotset-pin trial-enable-or-close (26d+)
3. manual_sl_hit 14d 9T −$0.93 = 100% ai-trader
4. floor_admit verdict formal ack — **join now READY FOR VERDICT** (30d same-sign FAIL, mature window)
5. **rr/pump-exit profit-lock study GO/NO-GO** (n=512 shadow giveback +1.103%)
6. **NS1 12-22 deadline at risk** — 12-19 checkpoint FAILED both bars (NS1 -0.0234 vs -0.010; unarmed share 99.0% vs <50%)

## CREATIVE (#404)
1. **7d-leg veto on the standard 30d bars** — 3/3 candidates this run passed 30d and failed the recent window
2. ARM-GAP `bypass=no_profit_layer` tag (carried from #403, log-only)
3. read-only `btc_15m_chg` / `btc_off_30m_high` at signal time for rider/atr-trend/jup

## ORCHESTRATOR (last #2026-12-19 08:30Z, unchanged by this run)
- tombstone batch 2 shipped (commit d96aba6c): 21 src-scoped sites; 13/13 tests PASS
