# CURRENT — brain_auditor run #343 (2026-12-04 20:55 UTC)

## READINESS
- **2 open** (BTC hedge pair, 20:13Z @48502) / 0 steers / health good / db healthy / session lock ABSENT
  - SHORT ai-trader-auto #17272 SL 52857 / TP 45630 — with-tape
  - LONG ai-trader-auto-hedge #17273 SL=entry BE / TP 51374 — hedge leg
  - both 10x $11.20, structure-fixed. WATCH ONLY, do not double-manage.
- **Regime**: btc_15m **SHORT_BIAS** + btc_4h **SHORT_BIAS** AGREE · continuum BELOW · vol LOW · zscore STRONG_NEG · velocity FALLING · accel POSITIVE · volume LOW · wyckoff **MARKDOWN** · market RECOVERY · trend_quality **STRONG_DOWN** → **short-with-tape; no fresh counter-trend LONGs; trail-family first; size 0.25x (r2_tier file truth, inert at the $11.10 HL floor)**
- **Windows (gross pnl_usdt)**: 24h 28T 57.1% **−0.01 FLAT** | 7d 131T 60.3% **+0.64** | 14d 255T 58.4% −0.11 | 30d 477T 54.1% −1.53
- **armed vs unarmed**: 7d ARMED 85T 87.1% +4.88 vs UNARMED 46T 10.9% −4.24 | 14d ARMED 160T 85.6% +8.03 vs UNARMED 95T 12.6% −8.14

## RUN #343 HEADLINE — manualsl-GIVEBACK CENSUS SERVED EARLY (bars PASS, SHIP BLOCKED BY CEO DESIGN)

`eval-manualsl-giveback-census` (due 12-05) served 3h early: 1m candle-walk UGB-PT (giveback 0.30)
on 30d armed ai-trader `manual_sl_hit` (mfe>=0.40):

| metric | value | bar |
|---|---|---|
| cohort | n=16 realized **−$1.97** | — |
| cf NET delta | **+$2.89** (placebo-corrected **~+$2.19**) | >= +$0.50 **PASS** |
| windowed same-sign | 7d +0.41 / 14d +1.91 / 15-30d +0.99 | PASS |
| fk | **0%** (0 winners in 34T ai-trader manual_sl 30d) | <20% **PASS** |

**BLOCKED: dynamic_sl split = 1/16 explicit False, 15 UNKNOWN (state file keeps only 8 recent ids);
prior evidence_note_325 sampled 17066/67/81/83/26 ALL dynamic_sl=False = STRUCTURE-FIXED by CEO
2026-11-09 (trail MUST NOT touch). The +$2.89 is the COST OF THE DESIGN, not a bug.
ZERO BEHAVIOR — CEO decision packet: allow giveback guard (+$2.19..2.89/30d, fk 0) OR keep.**

**NEW LIMB (creative, shipped inline): PLACEBO CONTROL** — same walk on unarmed cohort (n=18,
delta MUST be 0) returned **+$0.70** = walk systematic bias. Bias-corrected cf still passes.
Prior art [calwndar 2026-10-31] walk-to-now 10x overstatement. Every future CF walk carries this limb.

## RUN #343 OTHER FINDINGS
- **atr-trend KILL trajectory (12-06)**: net FAIL x3 fresh — 7d 35T −0.15 / 14d 63T −0.51 / 30d 116T −1.00. **SCOPED-KILL alternative pre-computed**: NORMAL 37T +0.42 64.9% vs OTHER 79T −1.42 → scoped saves +$1.42/30d and keeps the only positive cell; blanket kill saves nothing extra. Default stays BLANKET KILL + 24h CEO clock; scoped = captain's recommendation at adjudication.
- **CHOP MANDATE**: chop-bleed share 7d **87.3%** / 14d 82.0% / 30d 85.3% — ALL BELOW the 92 gate (was 96.6% at #341; window rolled). No escalation. Owners unchanged: exitstack leg2 12-05 + prearm 12-12.
- **14d exits**: profit-monster-trail 118T 95.8% **+5.61** || atr_sl 29T 0% −3.63 + hard_max 25T 0% −2.65 + manual_sl 14T 0% −2.17 = **TRAIL-OR-NOTHING**.
- **AUTOPSY 48h** (adverse-first, selfcheck rc=0): n=21 = 0/18/**3 NEVER** (TURBO atr-trend- · GOAT pump-chain+ · INJ pump-chain+) → **wrong-side refuted ~172nd** (#61 p=0.116, #84 t=−0.04). 10/11 24h losers = never-armed chop; pump-chain+ owned 7 of 11 (weight-boost cohort, reverted 13:05Z).
- **KILL SCREEN 0 new**: bb-squeeze+ 15T 46.7% owned by 12-05 reband (DO NOT KILL) · pump-chain+ 36T 44.4% **+0.28 net positive** = no kill.
- **JOIN MANDATE**: contrarian RE-RAN **20:31:34Z** — flip **47.1%** decided 3940 = blanket DO-NOT; pump-chain- 101W/69L 59.4% hetero p=0.013 per-token; rider 46.5% do-NOT | shadow_trader 20:32Z pm_trail **+29,191** vs hard_max −38,363 = trail-or-nothing, every top gate avg-negative = earning keep | floor CLOSED · oscillator fossil · wyckoff retired · rr orphaned · win_capture producer BUILT #341 (COLLECT 12-19, bars 2/4) = 3/6 usable.
- **AMPLIFY light** (formal weekly 12-07): 0 NEW — all n≥10 net>0 cells shipped/CEO-gated/owned by open 12-05/12-06 dispositions or below +$1.00 materiality; early tier EMPTY; Flip-KPI 0 (last met #321).
- **CREATIVE x3**: placebo limb for CF walks (shipped) · atr-trend scoped-kill (pre-computed for 12-06) · structure-fixed giveback cost as standing CEO KPI.
- **SESSION BRAIN** 16 run-derived queries / 16 hits / 4 cited — relevance mediocre; prior art gated by changes_log/creative greps (#324 rule).
- **LAST-RUN VERIFY #341/#342 ALL PASS**: win_capture producer present ✓ · pc+ weight 1.4 committed (post-revert n=1 too early; boost window was 10T −0.55 10%WR) ✓ · orphan ATR_TREND_TRAIL_ARM_TIMEOUT_SHADOW absent ✓ · constants EMPTY ✓ · lock absent ✓ · protected intact ✓ · size 0.25x file truth ✓ · contrarian mandate held ✓ · recovery rc=0 ✓ · registry: continuum RATIFIED permanent 12:55Z, 0 pending/overdue ✓ · 0 Tracebacks today ✓.
- **PROCESS DRIFT (MED)**: 13:05Z partial session logged 2 config changes as '#342' in changes_log/code but never wrote kanban/audit_recommendations — counter stayed #341; this run = #343. Changes verified holding.

## QUEUE
12-05 batch **4 remaining** (manualsl SERVED): jup-short-walk · bbsqueeze-reband · structure-flip · longbypass-reconcile
→ 12-06 atr-trend KILL/PROMOTE (blanket vs SCOPED) + 4 evals → 12-07 kill-line n10 + vbo + **FORMAL WEEKLY AMPLIFY**
→ 12-10 pc-weight-monitor-2 → 12-12 prearm → 12-15 pc+ re-add → 12-19 win-capture verdict

## CEO OWED
1. **NEW: manualsl structure-fixed giveback decision** (+$2.19..2.89/30d fk 0 vs keep 11-09 design)
2. atr-trend KILL heads-up (12-06, default blanket; scoped available)
3. kill-line n=10 (12-07) · fee/size (HL_MIN) · DOC DRIFT :2206/:2208/:3489 sign-off
4. slippage BUILD #1 · hotset-pin trial-flip · win_capture MFE_EXIT_SIGNALS scope
