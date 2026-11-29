# Current State — brain_auditor #318 2026-11-29 08:45 UTC
**Last Updated: 2026-11-29 08:45 UTC**
**Updated by: brain_auditor #318. Prior: #317 2026-11-29 04:52 UTC.**

## HEADLINE — manual_sl IS THE #3 PURE-LOSS ENGINE AND ITS GIVEBACK LEG WAS NEVER MEASURED
`manual_sl_hit`: 14d 19T 0%WR **-2.18** / 30d 29T 0%WR **-3.51** — 100% ai-trader, which sits in `PROFIT_MONSTER_BYPASS_SIGNALS` so PM trail + UGB-PT structurally never apply. Split 14d: **reached_arm 9T avg MFE 0.91 → -1.14** (gave back a +0.91% peak to a loss; BTC #17066/#17067 rode +1.42/+1.30% to -0.41 each) vs never_arm 9T -1.04. Prior art: `amplify-ugb-bypass-armgap` (DONE 11-18) measured ONLY the atr_sl leg (30d n=6, thin) and `amplify-mfe-giveback-armed-lossers-scope` (12-08) explicitly excludes CEO trades → **SHIPPED: `eval-manualsl-giveback-census` due 12-05** (1m candle walk, bars: cf_net>=$0.50/30d ∧ fk<20% ∧ same-sign; zero-behavior; live change CEO-gated).

## REFUTED-WITH-DATA (do not re-propose)
**Block jup LONG when meta says SHORT_BIAS** — 5/5 14d losers HIGH-regime, 4/5 meta SHORT_BIAS looked clean, but counterfactual kills **10 winners +0.83** while the meta_SHORT cohort nets **+0.01** (16T post-11-03). Would block winners to save nothing.

## CHOP MANDATE — TRIPLE BREACH (was 96/97/97 at #317)
| Metric | 7d | 14d | 30d |
|---|---|---|---|
| chop-bleed $ (never-armed share of loss) | **96.3%** (42/47) | **97.3%** (98/104) | **97.4%** (244/267) |
| ARMED | 59T 89.8% **+2.25** | 109T 92.7% **+5.91** | — |
| NEVER | 52T 19.2% **-4.18** | 129T 19.4% **-7.10** | — |

Remedy ownership unchanged: structure-stop redesign + `stop-family-entry-filter-shadow` (12-01). **Do NOT resurface prearm enforce** (deliberately OFF since 11-22, day-7 read CLOSED MOOT). RR 7d: avg win +0.0586 vs avg loss -0.1196 → breakeven WR **67.1%** vs actual 56.8% = loss SIZE still the lever.

## FINDINGS THIS RUN (pnl_usdt)
| Window | n | WR | pnl_usdt |
|---|---|---|---|
| 24h | 13 | 46.2% | **-0.54** |
| 7d | 111 | 56.8% | **-1.93** |
| 14d | 238 | 52.9% | **-1.19** |
| 30d | 610 | 52.6% | **-4.80** |

- 7d loser exits: atr_sl 18T **-2.40** · manual_sl 7T **-1.38** · hard_max 11T -1.18 vs pm_trail 47T **+1.81** (95.7%)
- **Autopsy 48h** (adverse-first, selfcheck PASS): n=14 = 2 never-adverse / 7 recovered / **5 NEVER (36%, 4/5 atr-trend stall)** → wrong-side streak continues (#61 p=0.116, #84 t=-0.04)
- **Kill screen: 1** — `ai-trader-pending` 25T 32% -0.28 → **NO KILL**: window 11-15..11-23 (stale 6d), cell decayed (wk +1.36 → -0.16 → -0.20), CEO manual domain → surfaces under existing manual_sl CEO-owed item
- Worst net cell atr-trend- SHORT 47T 53.2% **-0.95** = owned by wrong-side gate + tat-shadow 12-01 (EXTREME 8T avg_mfe 0.179 = no momentum, n<20)

## LAST-RUN VERIFY (#316/#317)
| Item | Result |
|---|---|
| ATR_TREND_WRONG_SIDE_BLOCK | ✅ live (constants:4827), 0 blocks = pending not broken; CTX-GATE knife floor blocked ME SHORT RSI 30.2 05:06Z |
| joins | ✅ re-ran 08:31Z: contrarian flip **47.8% n=3184 DO-NOT blanket** (rider chi2 p=6.4e-41 het; pc- token het p=0.0068 = per-signal only) · floor **p=0.7865 NO EDGE** route CLOSED |
| shadow_trader | 08:34Z pm_trail +24,575 vs hard_max -32,424 = trail-or-nothing |
| size-reduce | 0.25x file truth ✅ · constants EMPTY ✅ · session lock ABSENT ✅ · 0 Tracebacks ✅ |

## AMPLIFY (light screen; FORMAL WEEKLY due 11-30)
30d n≥10 net>0: atp NORMAL SHORT +1.00 (**DECAYED** wk +1.36→-0.16→-0.20, no closes since 11-23) · rider EXTREME LONG +0.66 (OWNED, due 11-30) · jup HIGH SHORT +0.28 (OWNED 12-05) · pc- NORMAL +0.15 (contrarian) · jup NORMAL LONG +0.19 (below materiality). n≥5 net>0.50: **EMPTY** → **0 new proposals, why-not in kanban**. Flip-KPI floor MET this week via #311 maker pilot.

## CONFIG — 0 changes
Nothing passed bars (kill = CEO domain · jup-bias-block refuted · generalization already rejected #316 · chop owned by 12-01). CEO_PROTECTED untouched.

## READINESS (2026-11-29 08:45Z) — 0 open, FLAT = CORRECT
BTC LONG #17164 (jup mirror) stopped **08:22 -0.15 atr_sl_hit** — counter to agreed SHORT_BIAS/SHORT_BIAS + STRONG_DOWN + wyckoff MARKDOWN; mirror = CEO Option-D domain, no gate lever passed bars.
Regime: both TFs SHORT_BIAS agreed / continuum BELOW / vol NORMAL / velocity SLOW / accel NEGATIVE / wyckoff MARKDOWN / trend STRONG_DOWN → **SHORTs only on alignment; no fresh counter-trend LONGs until 1m sustains reclaim WITH volume; trail-family first; size 0.25x; 0 steers; portfolio good.**

## QUEUE
**11-30** floor/ hl-copy-plus shadows + rider-extreme + atp cells + **WEEKLY AMPLIFY FORMAL** → **12-01** stop-family-entry-filter (owns structure-stop) + tat + win-capture + jup-atrsl + prearm-band + capture-leaderboard + stale-block + hotset → **12-03** kill-line → **12-05 eval-manualsl-giveback-census (NEW)** + jup-short-walk + bbsqueeze reband + structure-flip + linregfade → **12-06** be-arm-peak day-14 + gatesearm → **12-08** mfe-giveback-armed → **12-12** maker ALO.
**CEO owed:** atp RSI<35 dampen BEFORE 11-30 · **manual_sl cluster (fresh: 14d -2.18 / 30d -3.51, 9T reached-arm avg MFE 0.91 all lost)** · ALO pilot · hotset trial-flip · WINNER_CELL mult re-raise.
**Doc fixes owed:** skill shadow-source wyckoff row + gate_shadow path (#316).

Artifacts: brain/audit_recommendations.json, brain/creative_improvements.json (+2), data/shadow_disposition.json (eval-manualsl-giveback-census), data/contrarian_outcome_join.json, data/floor_admit_outcome_join.json.
