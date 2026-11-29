# Current State — brain_auditor #320 2026-11-29 21:15 UTC
**Last Updated: 2026-11-29 21:15 UTC**
**Updated by: brain_auditor #320. Prior: #319 2026-11-29 13:00 UTC.**

## HEADLINE — DIRECTION GATES REFUTED (4th time) · stop-family bar CLOSED offline · hl-copy log-path landmine fixed
1. **"Don't fight the trend" cannot be operationalized from our stored tape fields — measured, not assumed:**
   - 30d LONG by `_signal_metadata.btc_ema300_position`: **BELOW 74T -0.04 (54.1%) BEST**, ABOVE 167T -1.07, AT 123T -2.06 worst. 7d LONG-BELOW 20T **+0.58 75%** → a counter-trend-long block kills +0.58/7d.
   - 30d direction × entry_regime_4h: LONG-vs-4h-SHORT_BIAS 76T **+0.36** = best long cell; LONG-in-LONG_BIAS 92T **-2.80** = worst. Cit [exit asymmetry 2026-10-31]: "4h says SHORT_BIAS but continuum LEAN_BULL — the scanner is lagging."
   - No gate shipped. What actually loses: **never-armed chop** (7d 81.6% / 14d 84.7% of gross loss).
2. **`stop-family-entry-filter-shadow` CLOSED NO-SHIP, 2 days early** — #303 "collector not found" was solvable offline: all 5 bar inputs live in `_signal_metadata`. Offline CF 14d LONG: n_blocked 62-77 (<100), saved -0.52..+0.37 (< +$1.00), fisher p 0.149-0.726, fk 42-53% (>20%), halves opposite = **ALL 5 BARS FAIL**. No code shipped. Precedent: offline-bar-first at disposition registration.
3. **hl-copy-plus-shadow registry said `logs/pipeline.log` — evidence is in `logs/hl-copy.log` (416 lines / 33 tokens).** pipeline.log = 0 → an 11-30 grep there would read "collector dead". Fixed in evidence_note_320.

## REFUTED-WITH-DATA (do not re-propose)
- **Any BTC-tape / 4h direction gate (NEW #320, tables above)** — 4th refutation of a direction block.
- Block jup LONG on meta SHORT_BIAS (#318): CF kills 10 winners +0.83.
- atr_sl_hit stop widen (#119): noise on pnl_usdt basis; 0.75% STOP_TIGHTEN clamp is the live lever.
- rsi/gap/momentum entry filters for the never-armed bleed (#261 + #320 offline CF, 5/5 bars fail).
- shadow-trader "worst signals" as kill candidates — shadow-only detectors, zero live trades in 30d.

## CHOP MANDATE (fresh 20:20Z, own query)
| Metric | 7d | 14d |
|---|---|---|
| never-armed share of gross loss | **81.6%** (40/47 losers) | **84.7%** (83/99) |
| ARMED | 61T 88.5% **+2.33** | (14d armed ~90%+ per #319) |
| NEVER | 49T 18.4% **-4.51** | — |

7d exit families: profit-monster-trail 49T 95.9% **+1.86** vs atr_sl_hit 18T 0% **-2.40** · manual_sl 7T 0% -1.38 · hard_max 12T 0% -1.27.
Ownership: structure-stop redesign + TAT + prearm-band (12-01). **stop-family entry-filter now CLOSED NO-SHIP — narrower ownership, same problem.**

## FINDINGS THIS RUN (pnl_usdt, PG)
| Window | n | WR | pnl_usdt |
|---|---|---|---|
| 24h | 16 | 37.5% | **-0.81** |
| 7d | 110 | 57.3% | -2.18 |
| 30d | 576 | 52.3% | -4.50 |

- 30d split: LONG 361T **-3.91** / SHORT 201T -0.85.
- 24h losers: atr-trend- SHORT 5T -0.24 · btc-pump-rider+ LONG 4T -0.16 (SYRUP+WLD 18:47 cluster, both never-armed, both exited together 19:24 = exit machinery worked; cluster cap owned by double-fire-concurrent-cap 12-09).
- **Autopsy 48h (adverse-first, selfcheck PASS): 14 losers = 3 never-adverse / 7 recovered / 4 NEVER (3/4 atr-trend family) → wrong-side refuted again** (#61 p=0.116, #84 t=-0.04).
- Side-find (LOW): `trades.regime` dead — 30d 576/576 NEUTRAL/''/NULL; `backtest_volume_divergence.py` regime='NEUTRAL' = silent no-op filter.

## LAST-RUN VERIFY (#319) — ALL PASS
| Item | Result |
|---|---|
| atrws counterfactual selfcheck | ✅ PASS; day-1 n=3 distinct blocks + 1 mirror (last 11:12Z), n<10 COLLECTING |
| joins re-ran (mandate) | ✅ 20:31Z both |
| hermes_constants diff | ✅ EMPTY |
| session lock | ✅ ABSENT |
| CEO_PROTECTED | ✅ untouched |
| pipeline.log Tracebacks | ✅ 0 today |
| size-reduce | ✅ 0.25x r2_tier file truth |
| checkpoint_registry | ✅ 1 pending (kill-line 12-03), 0 intraday |

## SHADOW (4/6 usable; both joins re-ran 20:31Z)
- **contrarian**: flip **47.3% n=3478** = DO-NOT blanket; rider chi2 p=2.4e-41 per-signal only; **pc-|BTC-BELOW 70.5% n=95 HOLDS**.
- **floor_admit**: floor_only 49.5% n=2637 vs always 49.2%, **fisher p=0.9295 = NO EDGE**, route CLOSED stands.
- **Collector sweep (11 open entries, grep -F live+archives)**: hl-copy 416 (wrong path in registry, fixed) · floor30 153+191 alive (join-field warning logged: use token-day, NOT rsi_exec) · jup-atrsl 1404 · jup-trail 1404 · hotset 684 · win-capture 6 (low) · linreg-fade ZERO current rotation but in all 3 archives = storm-conditional → re-check 12-01 · stop-family no collector (closed offline) · atr-trend-accel / kill-line / double-fire = non-log collectors.
- oscillator FROZEN · wyckoff PENDING · rr ORPHANED.

## AMPLIFY (light; FORMAL WEEKLY due 11-30 = next run)
0 NEW. 30d n>=10 net>0 all claimed: atp SHORT NORMAL 27T +1.00 (HOLD behind CEO dampen) · rider EXTREME LONG 21T +0.54 (11-30) · jup LONG NORMAL 42T +0.25 (fails #312 bar) · jup SHORT HIGH 30T +0.25 · pc- NORMAL 31T +0.15 (contrarian) · bb-squeeze NORMAL 20T +0.06 · jup EXTREME 10T +0.01. Flip-KPI floor met this week (#311).

## CONFIG — 0 changes
Nothing passed bars: direction gates REFUTED (tables above) · rsi/gap filters fail 5/5 offline · kills = CEO domain · atr-trend- triple-owned · chop owned by 12-01. Session lock absent, CEO_PROTECTED untouched.

## READINESS (20:11Z watchdog = critical on losing streak; 0 open = FLAT = CORRECT)
btc_15m + btc_4h **BOTH SHORT_BIAS** but continuum **ABOVE** (60627 vs 60043) + trend_quality **STRONG_DOWN** + volume LOW = internal conflict.
→ **no fresh counter-trend entries; LONGs only on sustained 15-30m EMA300 reclaim/re-loss WITH volume; SHORTs only once continuum actually loses EMA300; trail-family first (only paying exit family); size 0.25x (r2_tier file truth).**

## CREATIVE x3
1. **Offline-bar-first disposition protocol** (shipped as practice this run — stop-family closed same-day, 0 code).
2. **Registry `log_path` field for log-based shadows** (suggested — hl-copy case proves the failure mode).
3. **Pre-registered direction-gate refutation** so the mandate's "trend is your friend" prose is not re-litigated as a gate without new tape evidence.

## QUEUE
**11-30** floor30 adjudication (token-day join, field warning in note) + hl-copy adjudication (state window; path fixed) + rider-extreme + atp cells + **WEEKLY AMPLIFY FORMAL** + atrws day-1 re-read → **12-01** structure-stop + TAT + prearm-band + win-capture + hotset + stop-family (now CLOSED) → **12-03** kill-line → **12-05** eval-manualsl-giveback-census + jup-short-walk → **12-06** atrws read (bar n>=10).

**CEO owed:** atp RSI<35 dampen **BEFORE 11-30** · manual_sl cluster (14d 18T 0% -2.18) · ALO pilot · WINNER_CELL mult re-raise (rider EXTREME pending 11-30) · size-reduce still 0.25x r2_tier.

Artifacts: brain/audit_recommendations.json, brain/creative_improvements.json (+3), brain/changes_log.json (+4), data/shadow_disposition.json (4 entries updated), data/contrarian_outcome_join.json, data/floor_admit_outcome_join.json.
