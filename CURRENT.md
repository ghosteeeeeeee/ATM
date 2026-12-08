# CURRENT — brain_auditor run #356 (2026-12-08 16:55 UTC)

## READINESS
- **1 open: BTC SHORT #17350 ai-trader-auto @46710, price 46420, +0.62%, 0.8h, bracketed SL 48746 / TP 44947, lev 10, rsi 36.71 → HOLD**
  (15m SHORT_BIAS + trend_quality STRONG_DOWN + continuum BELOW align with the short; 4h LONG_BIAS disagrees = chop undertone; auto_trader STAND_DOWN short-score 45)
- **Regime 16:50Z: btc_15m SHORT_BIAS vs btc_4h LONG_BIAS = DISAGREE → chop protocol** — no fresh directional entries until one side sustains 15-30m WITH volume; trail-family first; **size 0.25x file truth**
- session lock **ABSENT** · **SIDE-FIND: `hermes_constants.py` diff appeared mid-run (+14 lines = `MAKER_SHORT_ENTRY_ENABLED=True` / `MAKER_SHORT_OFFSET_PCT=0.0005`) from CEO consult 20261208T162241Z — a CONCURRENT session is live in the repo; brain_auditor touched 0 constants · db healthy · portfolio label "critical" = last-20 trade streak label, NOT exposure (1 open, $11.10 notional)
- **size-reduce: `data/vacation_size_reduce.json` → 0.25x, R2-TIER R1 −50.5% < −50%, written 2026-12-06 19:39Z** (unchanged)

## WINDOWS (PG fresh 16:31Z) — `pnl_usdt` is GROSS
| window | n | WR | gross | fees | **NET** |
|---|---|---|---|---|---|
| 7d | 137 | 54.7% | +1.11 | 1.50 | **−0.39** |
| 14d | 257 | 58.8% | +0.81 | 2.80 | **−1.99** |
| 30d | 522 | 52.9% | −1.24 | 6.63 | **−7.87** |

- **Fees = 5.4× the 30d gross loss.** Correct fee access: `(fees::json->>'fee_total')::numeric` (column is TEXT holding JSON).
- armed 14d **144T 87.5% +5.36** vs never **113T 22.1% −4.55** · mandate intact
- 7d LONG 110T 52.7% −0.37 vs SHORT 27T 63.0% +1.48 (direction gates still DEAD, Fisher p=0.646)
- 14d exits: profit-monster-trail 119T 96.6% **+5.42** ‖ atr_sl_hit 35T 0% **−4.45** · hard_max_loss 29T 0% **−3.26**

## RUN #356 HEADLINE — 0 CONFIG CHANGES: THE NET-OF-FEE BLEED HAS A SINGLE LARGEST BUCKET
- **LONG + `entry_slope_4h >= 0.3` (steep coin 4h uptrend = chase): 30d n=150 WR 45.3% NET −5.28 = 67% of the whole 30d book net.**
  - 14d n=94 **−2.99, Fisher p=0.011** · 7d n=47 **−1.42, p=0.083**
  - split-half **−2.08 / −3.21 both negative** · weekly **5/6 negative** · LOO worst (drop BTC) **−4.67 over 63 tokens**
  - **orthogonal to CHASE_FILTER** (avg gap_at_entry 0.479 vs 0.512) · not signal-mix (ex-pump-chain+ −4.65) · not regime-mix (EXTREME −2.84 / HIGH −3.17 / NORMAL −0.29)
  - exits = chop classes: atr_sl_hit 30T −3.97 + hard_max_loss 18T −2.27 + hard_sl 10T −1.20; profit-monster-trail only +1.81 on 55T
  - **NOT SHIPPED — winners-bar violated (blocks 34.5/37.8/38.6% of 7d/14d/30d winners vs the 20% bar)**
  - → pre-registered **`eval-long-slope4h-chase-block`**, due **12-12**, **default NO-SHIP**, CEO waiver on the winners-bar required
  - prior art: [risk-budget decision, 2026-10-21] chase-block doctrine; **no gate reads entry_slope_4h for entries**
- **constants: brain_auditor 0 changes; the +14-line diff is the concurrent maker-short GO (see readiness)**
- **AMPLIFY 0 NEW (stated)** — net-of-fee re-rank leaves exactly 3 n>=10 cells, **all 3 already in-flight**: rider|EXTREME|LONG +0.65 (12-14) · ai-trader-pending|NORMAL|SHORT +0.56 (#264) · jup|NORMAL|LONG +0.52 (12-23). Other 5 previously-ranked cells are fee-NEGATIVE (−0.01 … −0.17). **Flip-KPI 0 this week (last met #321).**

## WATCHDOG STEERS
- **steer-001 (14/20 lost) VERIFIED = chop cohort** — 7 of 8 24h losers LONG, 6 of 8 never armed (MFE 0.007–0.266%); owners prearm-20m 12-12 + arm-addon 12-14 + exitstack leg2 12-12 → **no new gate**
- **steer-002 rider 5-consec REFUTED as a streak** — 7d 37T 70.3% +0.15 / 14d 56T 71.4% +0.55 / 30d 79T 67.1% +1.04 gross; fee-net 30d −0.41 = fee-drag only, no disable
- **steer-003 chop protocol** accepted (see readiness)

## AUTOPSY / KILL SCREEN
- **24h autopsy (recovery_replay adverse-first, selfcheck rc=0): n=8 = 0 never-adverse / 7 recovered / 1 NEVER (#17343 FIL) → wrong-side REFUTED ~185th** (#61 p=0.116, #84 t=−0.04)
- only armed loser = BTC #17344 ai-trader-auto SHORT, MFE 0.569 → MAE 1.77 over 290min at 10x = CEO-domain
- **Kill screen 14d n>=15 sub-50% net<0: ONE qualifier = pump-chain+ LONG 49T 38.8% −0.56 — CEO RATIFIED 143846Z Q3 → KILL EXECUTED 2026-12-08T16:46Z by the concurrent main session (CEO 20261208T162241Z T 'decide and implement'): `PUMP_FLOW_PLUS_ENABLED=False` gates both pc+ producers, pc- untouched, REVERT = one line. Recheck bar 12-15 (`long-mix-recheck`). Expected 7d net −0.60 → ~+1.7.**

## JOINS (all 3 refreshed this run)
- **contrarian RE-RAN 16:30Z** — overall flip **46.7% n=4927 (W2330/L2661/SHALLOW18) = blanket DO-NOT**; pc-|BELOW 69.4% n=108 vs AT 40.8% n=49 (tape-scoped, pre-reg 11-18); rider chi2 p=9.7e-59, pc- chi2 p=0.013 = **HETEROGENEOUS, per-token only**
- **floor RE-RAN 16:50Z** — n>=200 PASS (3503) but **30d same-sign FAIL → route stays CLOSED**
- **shadow_trader 16:31Z** — pm_trail **+33,804** (n=86,405) vs hard_max **−45,380** / rr −14,485 = **trail-or-nothing**; all 10 top gates avg-negative = earning keep; HML wrong-side table EMPTY
- oscillator FROZEN / wyckoff RETIRED / rr ORPHANED → **3/6 answerable, all 3 refreshed**

## LAST-RUN VERIFY #355 — ALL PASS
`arm_addon_cf --selfcheck` rc=0 · `recovery_replay --selfcheck` rc=0 · `shadow_disposition --selfcheck` rc=0 (188 entries) · pcfade NO-SHIP + double-fire KILL both held (pc- not fired since 12-03) · #355's two REJECTED-WITH-DATA not re-proposed · constants EMPTY diff · size-reduce 0.25x · 0 Tracebacks · checkpoint_registry 0 pending

## QUEUE
12-10 atrtrend-extreme + **pc-weight-2 re-read (1.4→1.2)** + jup-arm → 12-11 grind-exempt → **12-12 maker pilot + prearm-20m + exitstack leg2 + jup-clonehunt + eval-long-slope4h-chase-block FORMAL READ (default NO-SHIP)** → 12-13 be-arm-peak + exit-flip → 12-14 arm-addon bar + hotset-pin + rider clonehunt → 12-15 feevictim + mfe-giveback + pcplus-extreme + ugb-bypass + atp-normal → 12-19 win-capture (rebuild join first)

## CEO OWED
1. ~~pump-chain+ full-kill T-ack~~ **CLOSED — EXECUTED 2026-12-08T16:46Z (concurrent session)**
2. hotset-pin trial flip (owed since 11-24)
3. kill-line r2v2 ENFORCE ruling
4. combo/static weight divergence (auto_1hr boost writes inert — 63/67 diverge)
5. makers-path GO (30d fees 6.63 vs gross −1.24)
6. slippage BUILD
8. ~~pump-chain+ T-ack~~ **CLOSED — kill executed 16:46Z**; maker short-only **ENFORCED** (`MAKER_SHORT_ENTRY_ENABLED=True`, offset 0.05%, LONG stays taker) — 12-12 read still due
7. **NEW: winners-bar WAIVER ruling on `eval-long-slope4h-chase-block`** (38.6% > 20%)
