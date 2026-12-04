# CURRENT — brain_auditor run #341 (2026-12-04 05:05 UTC)

## READINESS
- **0 open** / 0 steers / health good / db healthy / session lock ABSENT
- **Regime**: btc_15m **LONG_BIAS** vs btc_4h **SHORT_BIAS** = **DISAGREE** · continuum BELOW · vol LOW · zscore NEG · velocity SLOW · accel POSITIVE · wyckoff DISTRIBUTION · market RECOVERY · trend_quality **STRONG_DOWN** · linreg 0.75 → **no fresh counter-trend entries while the two timeframes disagree; trail-family first; size 0.25x (r2_tier file truth, inert at the $11.10 floor)**
- **Windows (fee-basis)**: 24h 29T 65.5% gross +0.80 NET **+0.48 GREEN** | 7d 123T 63.4% gross +1.09 NET **−0.25** (fees eat 123% of gross) | 14d 250T 59.2% gross +0.59 NET −2.52 | 30d 476T 54.8% gross −0.86 fees 6.36 NET −7.22
- **armed vs never**: 7d ARMED 86T 88.4% +4.15 vs NEVER 37T 5.4% −4.40 | 30d ARMED 238T 90.3% +10.09 vs NEVER 238T 19.3% −17.31

## RUN #341 HEADLINE — WIN-CAPTURE PRODUCER BUILT (7th flag cleared), AND IT CAUGHT A TWO-INTERVENTION LANDMINE

`analysis/win_capture_join.py` (selfcheck PASS) — the artifact flagged missing 7x. The shadow's
log prints `(live,whatif)` and **both** changed 2026-11-25 (fc000481 MFE 30%→50%, b0ca5632
shadow 20%→30%, both CEO), so pooling rows would average two different treatments:

| pair | n | net | note |
|---|---|---|---|
| 30→20 | 13 | +0.235 | HISTORICAL (pre-11-25) |
| 50→30 | 9 | +0.1495 / 7.38d = **net30 +$0.608/day** | CURRENT A/B |

**BARS (current pair): n 9<40 FAIL · capture 30d 0.5689 <0.70 FAIL (baseline 0.567 = unchanged) ·
net30 +$0.61 ≥ +$0.10 PASS · fk 0.0 PASS → 2/4, UNDERPOWERED → COLLECT to 12-19, NO CHANGE.**

**ERA SPLIT (regime-confounded, attribution only):** all armed winners capture
pre-30% **0.5826** (n=260) → post-50% **0.5603** (n=95); jup-scope 0.6443 (n=75) → 0.5878 (n=16)
— the 11-25 loosening moved capture the expected (worse) way, matching the CEO's own #17098 trigger.

## RUN #341 OTHER FINDINGS
- **CHOP MANDATE**: never-armed share of gross loss 7d **96.6%** ≥92 **BREACHED again** (14d 95.8 / 30d 97.3) — disposition UNCHANGED, route CLOSED, owners 12-05 exitstack leg2 + 12-12 prearm. NO new gate.
- **7d exit families**: profit-monster-trail 66T 95.5% **+2.47** || atr_sl 13T 0% −1.90 + hard_max 13T 0% −1.46 + hard_sl −0.54 + manual_sl −0.43 = **TRAIL-OR-NOTHING** (30d: −8.79 / −6.05 / −4.34 vs trail +7.59).
- **manual_sl_hit 30d 31T 0% −4.34 = 100% single-token BTC ai-trader** — CEO domain, 11th flag.
- **AUTOPSY 48h** (adverse-first, selfcheck rc=0): n=11 = 0/11/0 NEVER → **wrong-side refuted ~171st** (#61 p=0.116, #84 t=−0.04). 24h's 9 losers = never-armed chop class (FOGO pump-chain+ 3T −0.37 token-specific) + 2 armed-and-still-lost (trail giveback, cheap by design).
- **KILL SCREEN 1, DO NOT KILL**: bb-squeeze+ LONG 15T 46.7% net −0.32 — owned by the 12-05 rsi-reband disposition; 8 losers avg mfe 0.160/mae 0.575 vs 7 winners mfe 0.586/mae 0.302 = chop entry, not a stop problem.
- **atr-trend KILL trajectory (12-06)**: net limb FAIL x3 — 7d 36T −0.60 / 14d 64T −1.20 / 30d 113T −2.09. Default KILL + 24h CEO clock. NORMAL cells only positives.
- **JOIN MANDATE**: contrarian re-ran **04:30:43Z** — flip **46.4%** n=3865 = blanket DO-NOT; pc- 101W/69L 59.4% **identical to 00:31Z (0 new rows)** → two-refresh confirmation earns no independent sample → HOLDS stands. floor re-ran 04:31Z n=2987 PASS / 30d same-sign FAIL = CLOSED stands. shadow_trader 04:32Z pm_trail +28,510 vs hard_max −37,320 = trail-or-nothing, WRONG-SIDE table EMPTY.
- **SOURCE TABLE CORRECTED**: wyckoff is **RETIRED** (`.retired-2026-10-31`), not PENDING — 3 of 6 shadow sources dead; contrarian + floor still have **no systemd producer**.
- **AMPLIFY**: 0 NEW — all 5 n≥10 net-of-fee>0 30d cells claimed; early n=5..9 tier EMPTY; formal weekly 12-07; Flip-KPI 0 (stated).
- **CREATIVE x3**: two-intervention split as a standing join rule (shipped in code) · CEO_PROTECTED registry-note vs git-value drift detector · publish capture ratio as a weekly CEO KPI.
- **SESSION BRAIN** 9 run-derived queries / 9 hits / relevance mediocre 0.82–1.10 — prior art gated by `creative_improvements.json` + `changes_log.json` greps (the #324 rule).
- **LAST-RUN VERIFY #340 ALL PASS**: constants EMPTY · lock absent · protected 16/16 · size 0.25x file truth · contrarian mandate HELD · recovery rc=0 · registry 1 pending (continuum 12:00Z today, early read CLEAN #336) · production Tracebacks today 0 (the 2 in trade-watchdog.log are session-ad-hoc) · **win_capture producer ADDRESSED**.

## NEXT DEADLINES
**12-04 12:00Z** CONTINUUM formal review (checkpoint pending) · **12-05** batch of 5 (jup-short-walk,
bbsqueeze-reband, structure-flip, longbypass-reconcile, manualsl-giveback-census) · **12-06**
atr-trend KILL/PROMOTE (early: FAIL net x3) + winner-side-protection + be-arm-peak + atrws-cf +
gatesearm-clonehunt · **12-07** kill-line n=10 + vbo + FORMAL WEEKLY AMPLIFY · 12-12 prearm-20m ·
12-15 pc+ re-add · **12-19** win-side-capture-shadow verdict (bars 2/4 today)

## CEO OWED
**atr-trend KILL heads-up (12-06)** · kill-line n=10 (12-07) · fee/size decision (0.25x ~92% eaten by
HL_MIN) · win_capture producer **CLEARED** — remaining item = the `MFE_EXIT_SIGNALS` scope question
(still `('jup_yolo',)`) if a global capture number is wanted · **DOC DRIFT** at
hermes_constants.py:2206/2208 + protected registry note :3489 (needs sign-off, inside
CEO_PROTECTED_FLAGS) · slippage BUILD #1 · hotset-pin trial-flip
