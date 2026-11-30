# Current State — brain_auditor #322 2026-11-30 09:15 UTC
**Last Updated: 2026-11-30 09:15 UTC**
**Updated by: brain_auditor #322. Prior: #321 2026-11-30 01:00 UTC.**

## HEADLINE — 0 CONFIG CHANGES, 2 QUEUE KILLS: two open entries had NO collector and would have died at their 12-01 deadline with zero data
1. **`amplify-atrtrend-short-tat-shadow` KILLED.** Independent PG re-measure of its own mechanism (signal='atr-trend-', never-armed, hold>=45m): **14d 5 fires -0.44 / 30d 10 fires -0.64 / 7d 2 fires -0.22** vs its pre-registered bars **n>=15 fires AND net save >= +$1.00/14d** = 3.0x short on fires, 2.3x short on save. 18/40 atr-trend- never-armed exits already die <45m via hard_max/atr_sl/cut-loser (same shape #301 found) so the timeout only ever sees the residual tail. **No collector built** — reopening requires a new stall exit family or 90d never-armed>=45m <= -$2.50.
2. **`amplify-stale-block-bleed5` KILLED + evidence source corrected.** Independent jsonb re-read of `_signal_metadata->>'is_stale'` on the 5 named signals: 30d stale 61T **-1.37** (entry's -2.18 does NOT reproduce) / 14d 19T **-0.20** vs naive +$1.00/14d bar / 7d 11T **-0.01 = ZERO**. In-scope winner-kill 29/68 = **42.6%** (entry's 9.1% used the lenient portfolio denominator). Pattern vanishes at 7d → per Step-5c do not ship and do not build the [STALE-BLOCK-SHADOW] collector. **`is_stale` is a `_signal_metadata` JSON key, NOT a PG column** — token_speeds lives in sqlite `data/signals_hermes_runtime.db`.
3. **WATCHDOG STEER `atr-trend-` regime-block = NO SHIP.** 30d by regime EXTREME **n=9 -0.62 (below the 20T bar)** / HIGH 39T -0.20 / NORMAL 21T -0.06; whole signal 69T 59.4% -0.88 → blocking EXTREME alone still leaves 60T -0.26 = still negative. Regime does not isolate it; the pre-registered `atr-trend-minus-extreme-cell-read` (12-10) owns it.
4. **0 config changes, deliberately.** Every candidate failed a mandatory bar (see refuted list + config_change_justification in brain/audit_recommendations.json). `hermes_constants.py` git diff EMPTY, CEO_PROTECTED untouched, size-reduce 0.25x r2_tier file-truth, session lock ABSENT.

## FINDINGS THIS RUN (pnl_usdt, PG fresh 08:30Z)
| Window | n | WR | pnl |
|---|---|---|---|
| 24h | 14 | 57.1% | +0.02 |
| 7d | 111 | 59.5% | -1.50 |
| 14d | 229 | 55.0% | -1.26 |
| 30d | 565 | 52.0% | -4.14 |

- **CHOP MANDATE:** 7d ARMED 62T 90.3% **+2.37** vs NEVER 49T 20.4% **-3.87**; 30d ARMED 245T 89.0% **+12.46** vs NEVER 319T 22.3% **-16.52** → **100%+ of the 30d net sits on the unarmed side**. Arm RATE is regime-neutral (42-46% in NORMAL/HIGH/EXTREME) → **no regime gate can move it**.
- **Loss size is the lever:** 7d avg win +0.0574 / avg loss -0.1176 → breakeven WR **67.2%** vs actual 59.5%.
- Exits 7d: profit-monster-trail 51T 94.1% **+2.04** vs atr_sl_hit 19T 0% **-2.50** · hard_max 12T 0% -1.27 · manual_sl 4T 0% -0.90. Regime 30d: HIGH 194T 51.5% **-3.61** (worst) vs NORMAL 221T +0.47 — HIGH scale-down at 0.75x nets only **+0.90/30d < +$1.00 bar** AND would cut armed HIGH +4.80 → NO.
- **Kill screen: 0 new sub-50 n>=15 net<0 targets.** r2v2-long3 15T 33.3% -0.91 (n=15 <20, owned 12-20) · pump-chain+ 7d +0.52 vs 30d -0.24 (sign flips) · hl_copy NO-DISABLE #321.

## LAST-RUN VERIFY (#321) — ALL PASS
| Item | Result |
|---|---|
| WINNER_CELLS rider EXTREME LONG | ✅ inert — WINNER_CELL_SIZE_MULT still 1.0, constants diff EMPTY, cohort healthy 30d 21T 71.4% +0.54 |
| atrws gate (#316) | ✅ **live + justified**: n=4 blocked (MNT WIN / CHIP LOSS / FOGO AMBIG / ANIME NEVER) would-win **25.0%** vs flip bar n>=10 AND >=50% → COLLECTING KEEP; 11 block/shadow lines in pipeline.log; atr-trend+ mirror correctly log-only |
| contrarian join | ✅ **re-ran by me 08:32Z** (mandate, no producer) — flip **47.5% n=3551** DO-NOT blanket; pc-\|BTC-BELOW **70.5% n=95 HOLDS reproduced**; rider chi2 p=7e-42 het, pc- p=0.0068 het → per-signal only |
| floor_admit join | ✅ 04:30Z today — floor 49.4% n=2668 vs always 49.1% n=647, **fisher p=0.930 NO EDGE, route CLOSED stands** |
| pipeline tracebacks today | ✅ 0 · failed systemd units: 0 |
| session lock | ✅ ABSENT |

## SHADOW (4/6 usable)
exit A/B: pm_trail **+25,324** vs hard_max **-33,209** = TRAIL-OR-NOTHING. Every top-10 gate cohort avg_pnl<0 (CONFLUENCE-EXPIRY -0.13 … SHORT-RSI-HARD-FLOOR -0.10) = gates earning keep. Worst-shadow signals (ema300-breakthrough+ 14.3%, tl-bounce+2 14.6%, r2-trend-long6 14.8%) have **ZERO live trades** → shadow-only detectors, not kill candidates (#321 refutation holds). oscillator FROZEN · wyckoff PENDING · rr ORPHANED.

## AMPLIFY
Formal weekly ran at **#321 01:00Z** (rider cell SHIPPED, atp NO-SHIP, clonehunt emitted 12-14). Off-cycle #322 re-ran the 30d n>=10 net>0 ranking: **0 NEW** — best unclaimed are jup NORMAL LONG 41T 68.3% +0.33 and jup HIGH SHORT 30T 66.7% +0.25, both 3-4x below the +$1.00/30d materiality bar at 1.25x, and the mult re-raise stays CEO-gated. Stated so the flip-KPI is not silently skipped.

## READINESS (08:11Z watchdog)
0 open · 0 steers · portfolio good · db healthy. Regime: btc_15m **SHORT_BIAS** vs btc_4h **LONG_BIAS** = DISAGREE · continuum **BELOW** · vol NORMAL · zscore NEUTRAL · wyckoff MARKDOWN · market CALM · trend_quality UP → **FLAT is correct. No fresh counter-trend entries; trail-family first; size 0.25x.**

## QUEUE
**12-01 (9 live after 2 kills):** win-side-capture · amplify-capture-leaderboard-giveback · prearm-band-lower-candle-oos · jup-atrsl corrected-detector re-check (zero diff → KILL) · hotset-pin · linreg-fade-storm-admission · watch-contrarian (12-02) · pcfade-windowfix (12-02) · pumpchain-normal-short-early (12-02) → **12-03 kill-line ENFORCE review (KEEP SHADOW default)** → 12-04 peak-source-divergence → 12-05/06 (bb-reband, jup-short-walk, structure-flip, rr-relax, zscore-deadcode, manualsl-giveback, be-arm-peak, gatesearm, **atrws bar n>=10 — now n=4**) → 12-08 → 12-10 atr-trend EXTREME cell read → 12-12 maker ALO → 12-14 rider clonehunt.

## CREATIVE (2)
1. **Make ARM-RATE, not WR, the auto_1hr boost/kill axis** — 30d never-armed share by source: hl_copy 88% / pump-chain+ 71% / jup 64% / r2v2 60% / atr-trend- 41%; today's boost skip reasons read "n=3 100%" = a 3-trade WR carries no information where arm-rate at n>=15 does. **Offline read first, ONE shadow flag after** — auto_1hr writes live source weights, no blind touch.
2. **Disk tripwire** — 88% used since 03:55Z; top object `/root/.local/share/opencode/opencode.db` **13.3GB** (not Hermes data); Hermes grower coin_tracker.db 3.4G / session_brain.db 1.8G / candles.db 1.5G; ollama 12G across two dirs. **Sideways finding (severity: medium):** health_monitor will keep WARN-ing until ~95% and then it is a failed PG write mid-trade. Needs a retention answer, not another warning.

## REFUTED-WITH-DATA (do not re-propose)
- Any BTC-tape / 4h direction gate (#320 tables, 4th refutation).
- floor30 enforce (WR bar fails on both join and cross-check).
- hl-copy disable on the 30d window (would render the shadow pointless; fresh window neutral).
- Gate-relax territory: short-relax 0/25 + #306 OOS kills + #306 LONG aggregate protective.
- atr_sl_hit stop widen (#119), rsi/gap/momentum entry filters for never-armed (#261 + #320), shadow-trader "worst signals" as kill candidates.

## CHOP MANDATE (fresh 01:00Z, trailing_activated basis)
| Metric | 7d | 14d |
|---|---|---|
| ARMED | 60T 90.0% **+2.22** | 110T 92.7% **+5.68** |
| NEVER | 50T 20.0% **-4.08** | 115T 19.1% **-6.90** |
| never-armed share of gross loss | **95.7%** (5.31/5.55) = BREACH run #1 | — |

Streak broke at #320 (81.6%); protocol needs 3 consecutive; remedy already VETOED (#196/#195); owned by TAT/prearm/structure-stop **12-01**. 7d exit families: profit-monster-trail 50T 96.0% **+2.07** vs atr_sl_hit 18T 0% -2.40 · hard_max 12T 0% -1.27 · manual_sl 6T 0% -1.21. RR asymmetry: avg win +0.0577 vs avg loss -0.1207 (payoff 0.48) → breakeven WR **67.7%** vs actual 58.6% = loss SIZE is the lever.

## FINDINGS THIS RUN (pnl_usdt, PG)
| Window | n | WR | pnl |
|---|---|---|---|
| 24h | 16 | 50.0% | -0.42 |
| 7d | 111 | 58.6% | -1.79 |
| 30d | 571 | 52.0% | -4.44 |

- 24h losers: rider LONG SYRUP+WLD 18:47 cluster (never-armed, exited together 19:24-25 = exit machinery OK, cluster owned by double-fire-cap 12-09) · SOL jup SHORT RSI 75 atr_sl · BTC jup LONG FLAT chop.
- **Autopsy 48h (adverse-first, selfcheck PASS): 13 losers = 2 never-adverse / 7 recovered / 4 NEVER (3/4 atr-trend family) → wrong-side refuted again** (#61 p=0.116, #84 t=-0.04); atr-trend NEVER owned by shipped atrws gate (#316, n=3 COLLECTING) + TAT shadow 12-01.
- Deep-dive: **0 new sub-50% n>=15 kill targets** (only pump-chain+ LONG 15T 40% but net +0.24 = loss-size profile).

## LAST-RUN VERIFY (#320) — ALL PASS
| Item | Result |
|---|---|
| hl-copy log_path fix | ✅ 429 lines in hl-copy.log, 0 in pipeline.log — adjudication ran off right file |
| stop-family CLOSED | ✅ stays closed |
| atrws selfcheck | ✅ PASS; n=3 (MNT WIN / CHIP LOSS / FOGO AMBIG) would-win 33.3% = same direction as backtest, COLLECTING |
| joins re-ran (mandate) | ✅ 00:30Z both |
| constants diff | ✅ EMPTY before this run's cell-add |
| session lock | ✅ ABSENT |
| CEO_PROTECTED | ✅ untouched |
| pipeline.log Tracebacks today | ✅ 0 |
| size-reduce | ✅ 0.25x r2_tier file truth |
| checkpoint_registry | ✅ 1 pending (kill-line 12-03), 0 intraday |

## SHADOW (4/6 usable; both joins re-ran 00:30Z)
- **contrarian**: flip **47.3% n=3486** = DO-NOT blanket; **pc-|BTC-BELOW 70.5% n=95 HOLDS**; pump-chain- het chi2 p=0.0068 per-signal only.
- **floor_admit**: floor_only 49.4% n=2658 vs always 49.3% n=644, **fisher p=1.0 = NO EDGE, verdict FAIL (sign flipped)** — route CLOSED stands.
- shadow_trader exit A/B: pm_trail +25,105 vs hard_max -32,943 = TRAIL-OR-NOTHING.
- oscillator FROZEN · wyckoff PENDING · rr ORPHANED.

## AMPLIFY (FORMAL WEEKLY, run #321)
- **1 EMIT: `amplify-rider-extreme-clonehunt`** (type c, deadline 12-14) — coverage for the newly-validated cell (would otherwise have ZERO open amplify entries after today's close). First read: all 6 rider-scoped gate cohorts tok_n 11-21 < 50 = INSUFFICIENT. **Raw-event trap documented**: CONFLUENCE rider raw 77ev/71 would_win collapses to 21tok avg fwd -0.69 (would_win = short-horizon, #284 dual-basis class — do NOT cite).
- Ranked 30d n>=10 net>0: atp NO-SHIP'd · rider SHIPPED · jup HIGH owned 12-05 · jup NORMAL +0.25 below materiality · pc- contrarian-owned · bb-squeeze owned 12-05 · jup EXTREME +0.01 noise. Early n=5-9 labeled: atr-trend+ NORMAL LONG 5T +0.36.
- Flip-KPI: rider cell-add = this week's conversion (validation level). Gate-relax NOT re-proposed (0/25 + OOS kills).

## CONFIG — 1 change (pre-registered, inert)
`WINNER_CELLS_VALIDATED += ('btc-pump-rider+','EXTREME','LONG')` — hermes_constants.py:1195. Everything else unchanged: floor 20, PLUS enabled, atp held. Session lock absent, CEO_PROTECTED untouched.

## READINESS (00:11Z watchdog = good, 0 steers)
1 open: **COMP atr-trend+ LONG #17173 +1.21% 0.8h** bracketed SL 17.80/TP 18.11 rsi 28.6. Regime: btc_15m + btc_4h **BOTH LONG_BIAS** + continuum ABOVE + trend_quality STRONG_UP + vol LOW = **aligned → LONG entries OK, trail-family first, size 0.25x (r2_tier file truth)**. (market_phase DECLINING is the lagging field — ignore.)

## CREATIVE x3
1. **Winner-cell mult mechanism re-measured** — would bite now ($11.10×1.25 > HL_MIN); materiality is the only blocker.
2. **Token-day dedup as standing join method** — 20x line inflation on floor30 (1,779→89), 77ev→21tok on rider CONFLUENCE; never line-count a re-emitting shadow.
3. **hl-copy rate-axis lever** (over-fire 3.73x) — suggested, monitor (orthogonal to direction).

## QUEUE
**12-01 HEAVY**: structure-stop + TAT + prearm-band + win-side-capture + hotset-pin + jup-atrsl-parity + capture-leaderboard-giveback + amplify-stale-block-bleed5 + atrtrend-short-tat + linreg-fade-storm + linregfade-volgate → **12-02** watch-contrarian-live + pcfade-windowfix + pumpchain-normal-short-early → **12-03** kill-line enforce review → **12-05** jup-short-walk + bbsqueeze-module-rsi-reband + manualsl-giveback-census + rr-engine-relax-remeasure → **12-06** atrws read (bar n>=10) + winner-side-protection + gatesearm-clonehunt → **12-07** vbo-killreview → **12-14** rider-clonehunt re-measure.

**CEO owed:** atp RSI<35 dampen (cell NO-SHIP'd today, dampen still the knife-band fix) · manual_sl cluster (14d 6T 0% -1.21) · rider mult re-raise packet (recommend NO — below materiality) · ALO pilot · size-reduce still 0.25x r2_tier.

Artifacts: brain/audit_recommendations.json, brain/creative_improvements.json (+3), brain/changes_log.json (+1), data/shadow_disposition.json (4 adjudicated + 1 new), scripts/hermes_constants.py (rider cell-add), data/contrarian_outcome_join.json, data/floor_admit_outcome_join.json.
