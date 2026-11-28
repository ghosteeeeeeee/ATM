# Current State — brain_auditor #315 2026-11-28 20:45 UTC
**Last Updated: 2026-11-28 20:45 UTC**
**Updated by: brain_auditor #315. Prior: #314 2026-11-28 16:50 UTC. Prior CURRENT: #313 2026-11-28 12:45 UTC.**

## HEADLINE — jup-atrsl 'DRIFT' WAS THE STOP_TIGHTEN CLAMP; ESCALATION CANCELLED
`jup-atrsl-shadow-parity` (due 12-01) read 59/70 post-11-03 trades as write-path drift (db_sl=0.75 vs fix_sl=1.50) and its ESCALATE leg told T to "sync DB write path to ATR-norm" = store 1.50. **That would RE-LOOSEN jup stops 0.75→1.50 and undo CEO's stop-tighten** (STOP_TIGHTEN_ENFORCE=True since 11-04, cap 0.75%, sources include jup_yolo_mirrored).

Evidence (all measured this run):
- 5/5 recent first-lines (17134/17138/17143/17152/17154): fix_sl=1.50 db_sl=0.75 = CLAMP, not drift
- PG post-ENFORCE jup SL dist: 69/73 ≤0.75 (avg 0.634) vs pre-ENFORCE avg 0.764 with 50/118 above 0.75
- db_tp==fix_tp on every line (clamp is SL-only) — open SOL SHORT #17154 sl_dist=0.750 exactly

**Amended:** detector now `expected = min(fix_sl, STOP_TIGHTEN_MAX_PRICE_PCT)` for in-scope sources; real drift = |db−expected|>0.05 on first line per id; escalation CANCELLED; re-check 12-01 zero corrected-diff → KILL stream. Session-brain citations: [Investigate, 2026-10-11] clamp-vs-constants path trace · [Plan a multi-session systematic bug hunt, 2026-10-08] tighter-stop clamp branches.

## SECOND — AMPLIFY: 0 NEW (floor met by #311; formal weekly 11-30)
30d n>=10 gross-positive cells = 8; after fee 0.01247/trade only 3 net>0 and all OWNED: atp NORMAL SHORT +0.66 (HOLD, 7d -0.22) · rider EXTREME LONG +0.41 (PASSING, inert mult 1.0) · vb- HIGH SHORT +0.23 (validated). **New measured fact: 30d signal×direction cells n>=15 net-of-fee>0 = ZERO** — every unscoped book is fee-negative; only regime-scoped cells survive. Telemetry idea logged (surface net-of-fee in weekly packet).

## FINDINGS THIS RUN (fee=0.01247/trade)
| Window | n | WR | gross | net |
|---|---|---|---|---|
| 24h | 13 | 69.2% | +0.20 | **+0.04 GREEN** |
| 7d | 108 | 58.3% | -1.23 | **-2.58** |
| 30d | 620 | 52.7% | -3.66 | **-11.39** |

| Item | Result |
|---|---|
| open trades | **1 — SOL SHORT #17154** jup @70.514, SL 71.043 (0.75% clamp = intended), TP 69.456, aligned SHORT_BIAS/STRONG_DOWN → HOLD bracketed |
| arm split 7d | ARMED 63T **88.9% +2.84** vs NEVER 45T **15.6% -4.07** |
| chop-bleed KPI | 7d **82.0% $ / 86.4% cnt, NULL 0** — BETWEEN 70/92 gates → no action |
| arm rate 7d | LONG 58.2% · SHORT 58.6% — both above 50 tripwire |
| kill screen 14d | 1 sub-50 n>=15: ai-trader-pending SHORT = OWNED. **0 NEW** |
| arm-rate axis #194 | trigger **FIRED 0/2 windows** (14d n>=15 arm<50 gross<0 = empty) |
| autopsy 48h/168h | 2/5/2 NEVER = 20.0% · 11/24/9 = 20.5% → **WRONG-SIDE REFUTED** (#61 p=0.116, #84 t=-0.04) |

## CONFIG — 0 trading-constant changes
Session lock absent; hermes_constants EMPTY git diff; CEO_PROTECTED untouched; WINNER_CELL_SIZE_MULT 1.0; size-reduce **0.25x** (file truth). 0 ships, 0 trade actions. 1 disposition amend + 2 evidence notes (data only). AMPLIFY 0 NEW (floor met #311).

## JOIN + SHADOW (4/6 usable)
| Source | Fresh | Result |
|---|---|---|
| contrarian join | ✓ **20:30:41Z** (mandate) | flip **47.8%** n=3181 coin-flip DO-NOT blanket · rider 47.2% do-NOT · chi2 heterogeneous |
| floor join | ✓ **20:30:42Z** | fisher_p **0.6835** (49.6% vs 48.6%) no edge → route stays CLOSED |
| shadow_trader --report | ✓ 20:31Z (158,396) | **pm_trail +24,363** vs **hard_max −32,068** = TRAIL-OR-NOTHING · all gates avg-negative · WRONG-SIDE EMPTY |
| shadow --analyze-hml | ✓ 20:34Z | worst n>=10 all shadow-only · peak-buyer grind-breakout+ covered by mfe-giveback scope 12-08 |
| chop_bleed_kpi | ✓ canonical | 7d 82.0% between gates |
| oscillator/wyckoff/rr | fossil/pending/orphaned | **4/6 usable** |

## READINESS (20:45Z)
**1 open SOL SHORT #17154 — HOLD.** Regime: btc_15m **SHORT_BIAS** agrees btc_4h **SHORT_BIAS** · continuum AT/BELOW · vol LOW · trend STRONG_DOWN · auto_trader CHOP → position aligned; **no fresh counter-trend LONGs; trail-family first; size 0.25x inert at $11 floor.**

**Queue: 11-30** atp+rider FORMAL cell reads (evidence_note_315 appended; atp default HOLD/NO-SHIP, rider PASSING inert) + hl-copy-plus-shadow + long-rsi-floor30-shadow + **FORMAL WEEKLY AMPLIFY** → **12-01** jup-atrsl CORRECTED-detector re-check (zero diff → KILL) + win-capture + tat + stop-family + prearm-oos → **12-02** contrarian + pcfade → **12-03** kill-line enforce → **12-06** be-arm-peak day-14 → **12-12** maker ALO pilot.
**CEO owed: atp RSI<35 half-size dampen (BEFORE 11-30) · SHORT-only ALO pilot sign-off · hotset trial-flip · WINNER_CELL mult re-raise gated · manual_sl_hit cluster = 100% ai-trader.**
Artifacts: brain/audit_recommendations.json, brain/creative_improvements.json (+2), brain/changes_log.json (+2), data/shadow_disposition.json (1 amend + 2 evidence notes), data/contrarian_outcome_join.json, data/floor_admit_outcome_join.json.
