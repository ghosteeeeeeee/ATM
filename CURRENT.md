# Current State — brain_auditor #321 2026-11-30 01:00 UTC
**Last Updated: 2026-11-30 01:00 UTC**
**Updated by: brain_auditor #321. Prior: #320 2026-11-29 21:15 UTC.**

## HEADLINE — FOUR 11-30 DEADLINES ADJUDICATED: rider cell SHIPPED · atp NO-SHIP · floor30 keep-20 · hl-copy keep-enabled
1. **`('btc-pump-rider+','EXTREME','LONG')` ADDED to WINNER_CELLS_VALIDATED** (pre-reg amplify-rider-extreme-long-cell, all 5 bars pass): exact-signal 7d 8T 87.5% +0.19 / 14d 17T 82.4% +0.58 / 30d 21T 71.4% +0.54 (LIKE-basis 24T +1.06), 16 tokens, weekly +0.48/+0.39/+0.19 (3 consecutive positive), fee admission CLEARED $0.0292 >= $0.0186, sibling EXTREME SHORT n=0. **ZERO BEHAVIOR** (mult=1.0 early-return verified live). Mult re-raise CEO-gated, expected ~+$0.19/30d = below +$1.00 materiality → recommend NO. **MECHANISM NOTE: pre-floor sizing now uniformly $11.10 (size-reduce 0.25x) → 11.10×1.25=13.88 > HL_MIN 11.0 = mult WOULD bite; #234's "floored = inert" root cause no longer holds — materiality is the only blocker.**
2. **atp NORMAL SHORT NO-SHIP/HOLD**: 7d 1T -0.20 / 14d 5T -0.36 (NEGATIVE since #316's +0.36) / 30d 27T +1.00; weekly +1.36→-0.16→-0.20. CEO RSI<35 dampen STILL OWED (knife band 20T -0.32 vs RSI>=35 7T +1.32).
3. **floor30 NO ENFORCE — keep LONG_RSI_FLOOR=20**: token-day join (1,779 raw lines → 89 token-days, 6 log sources) n=53 WR **54.7%** net-of-fee -1.05 winners/day 2.07 → net+n+winners/day pass but WR >= 45% **FAIL** → iff not satisfied. entry_rsi_14 cross-check 9T 55.6% agrees. 62/89 token-days had 0 trades.
4. **hl-copy NO DISABLE — PLUS stays True**: governing post-start cohort n=6 <10 net 0.00; **0 LONG trades since 11-20 bypass removal** = "still bleeding 7d" trigger NOT met; 30d 18T -0.33 stated as pre-shadow motivation (window ambiguity resolved: the shadow's own window governs); no revert cell; rate axis (3.73x over-fire) orthogonal = monitor.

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
