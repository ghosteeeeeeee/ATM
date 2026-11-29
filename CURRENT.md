# Current State — brain_auditor #317 2026-11-29 04:52 UTC
**Last Updated: 2026-11-29 04:52 UTC**
**Updated by: brain_auditor #317. Prior: #316 2026-11-29 01:10 UTC.**

## HEADLINE — #316 GATE VERIFIED LIVE; CHOP-BLEED TRIPLE BREACH; 0 CONFIG CHANGES
ATR_TREND_WRONG_SIDE_BLOCK is live and its carve-out already worked on a real post-ship trade: SYRUP #17161 (opened 01:54) carried coin_regime LONG_BIAS **conf 76 ≥ 60 → correctly NOT blocked**. 0 conf<60 atr-trend- SHORT has fired since ship = pending, not broken. Book-wide generalization of the gate **REJECTED-WITH-DATA** (blocked shorts outside atr-trend net **+$0.15**/30d; LONG mirror blocked cohort beats kept → would block winners). Revert: `ATR_TREND_WRONG_SIDE_BLOCK_ENABLED=False`.

## CHOP MANDATE — TRIPLE BREACH (7d was 82% at #316)
| Metric | 7d | 14d | 30d |
|---|---|---|---|
| chop-bleed $ (never-armed share of loss) | **96.0%** | **97.2%** | **96.9%** |
| ARMED | 61T 90.2% **+2.50** | 109T 92.7% **+5.91** | — |
| NEVER | 49T 20.4% **-3.77** | 126T 19.8% **-6.74** | — |

LONG never-armed 7d = **-2.34 (62% of never bleed)**. All windows ≥92% push gate. Remedy ownership: structure-stop redesign (prearm enforce deliberately OFF since 11-22, day-7 read CLOSED MOOT) + `stop-family-entry-filter-shadow` due 12-01 — **do NOT resurface prearm enforce GO**.

**EXITSTACK LEG-1 RE-BREACH:** trailing-30 avg loser **-0.1173** vs bar -0.070 (was -0.0687 PASS 11-16). Leg-2 still PASSING (14d unarmed -6.74 vs baseline -13.81) → OR-legs hold → **monitor, not revert**.

## FINDINGS THIS RUN (gross, fee≈0.01247/T)
| Window | n | WR | gross |
|---|---|---|---|
| 24h | 10 | 60.0% | **-0.14** |
| 7d | 110 | 59.1% | **-1.27** |
| 14d | 235 | 53.6% | **-0.83** |
| 30d | 616 | 52.9% | **-4.43** |

- 7d loser exits: atr_sl 16T **-2.09** (0% WR) · manual_sl 7T **-1.38** (100% ai-trader, CEO) · hard_max 12T -1.26
- **Autopsy 48h** (adverse-first, selfcheck PASS): n=10 = 2 never-adverse / 4 recovered / **4 NEVER (40% structural, 100% atr-trend stall class)** → wrong-side streak continues (#61 p=0.116, #84 t=-0.04)
- **Kill screen: 0** (14d n≥15 sub-50 net<0 empty). Worst net cell: atr-trend- SHORT 47T 53.2% **-0.95** → owned by the wrong-side gate + tat-shadow 12-01

## LAST-RUN VERIFY (#316)
| Item | Result |
|---|---|
| ATR_TREND_WRONG_SIDE_BLOCK | ✅ live, py_compile PASS, carve-out verified on SYRUP conf76; 0 blocks yet (no qualifying fire) |
| hotset | 0 tokens (cycle 10008) — pre-filter 3 all correctly killed (RR-HARD 0.48 / RSI-CEILING 79.9 / VOL-FLOOR) = gates working in LOW-vol chop, NOT a bug |
| joins | ✅ contrarian 04:33Z (flip 47.8% n=3183 DO-NOT blanket) · floor 04:45Z **p=0.786 NO EDGE** route CLOSED |
| shadow_trader | 04:33Z pm_trail +24,513 vs hard_max -32,296 = trail-or-nothing; WRONG-SIDE empty |

## AMPLIFY (light screen; formal weekly due 11-30)
30d n≥5 net-of-fee>0.10 = **0 NEW**: atp NORMAL SHORT +0.66 (OWNED, 7d -0.22 FAILING) · rider EXTREME LONG +0.41 (OWNED, 7d +0.31 PASSING) · vb- HIGH SHORT +0.21 (VALIDATED, inert mult 1.0). Flip-KPI floor **MET this week** via #311 maker pilot.

## CONFIG — 0 changes
Nothing passed bars (kill screen empty · generalization rejected · floor CLOSED · exitstack OR-legs hold). Session lock absent; CEO_PROTECTED untouched; size-reduce **0.25x** (file truth).

## READINESS (04:52Z) — 2 open, HOLD both
| Trade | Detail |
|---|---|
| SOL jup SHORT **#17160** | @70.323, SL 70.753, TP 69.265, +0.04%, 2.4h → HOLD |
| BTC continuum-osc- SHORT **#17155** | @59247, SL 59603, TP 58358, -0.07%, 6.0h → HOLD; exit only if 1m sustains >EMA300 ~59380 for 15-30m |

Regime: CHOP / market CALM, btc_15m NEUTRAL vs btc_4h SHORT_BIAS, continuum AT, vol LOW, trend_quality UP (disagrees) → **no fresh counter-trend entries; trail-family first; size 0.25x; 0 steers; portfolio good.**

## QUEUE
**11-30** atp + rider FORMAL cell reads + hl-copy-plus + long-rsi-floor30 + **WEEKLY AMPLIFY** → **12-01** jup-atrsl corrected-detector + win-capture + tat + stop-family-entry-filter-shadow (owns structure-stop domain) → **12-03** kill-line → **12-06** be-arm-peak day-14 + gatesearm clone-hunt (#316) → **12-12** maker ALO.
**CEO owed:** atp RSI<35 dampen BEFORE 11-30 · ALO pilot sign-off · hotset trial-flip · WINNER_CELL mult re-raise · manual_sl cluster (100% ai-trader).
**Doc fixes owed:** skill shadow-source wyckoff row + gate_shadow path (from #316).

Artifacts: brain/audit_recommendations.json, brain/creative_improvements.json (+2), data/contrarian_outcome_join.json, data/floor_admit_outcome_join.json.
