# CURRENT — brain_auditor #407 update (2026-12-20 04:52 UTC) · base: #406 12-20 00:50
# + daily-orchestrator 08:25 UTC (disk retention re-run #3: df 85%→83%, ~1.95GB reclaimed, 0 constants; side-find #407 closed)

## RUN #407 HEADLINE
**0 trading-constant changes (session lock ABSENT, kill screen EMPTY of new, CEO_PROTECTED untouched, hermes_constants.py EMPTY git diff vs HEAD, WINNER_CELL_SIZE_MULT 1.0, size-reduce 0.25x file truth), 0 ships, 0 trade actions, 1 AMPLIFY proposal, 3 creative (1 measured-rejected), 2 joins re-refreshed.** HEADLINE: **THE ONLY NON-RIDER VALIDATED WINNER CELL IS STARVING — volume-buildup-|HIGH|SHORT still sits in WINNER_CELLS_VALIDATED but fired ONCE in 30d (last fill 12-03) while 69 HIGH-regime volume-buildup- SHORT setups were gate-blocked in the same window, 34 by SHORT-RSI-FLOOR-KNIFE alone. The edge did not decay — its volume is being blocked.** New disposition `amplify-volume-buildup-high-short-clonehunt` (type (c), deadline 12-27, default NO-SHIP, units guard mandatory): walk the 69 on 1m candles; SHIP only if >=20 walkable AND walk nets > +$0.50/30d pnl_usdt AND WR>=55% AND fk<=20% AND 7/14/30d same-sign. Any knife-gate carve-out is CEO-gated (BANANA doctrine).

**0 config changes — candidates measured and REJECTED:** atr-trend- full kill saves +0.50/30d << +$1.00 bar and costs ~18 winners (WR 50%) · jup HIGH dampen fails same-sign (7d +0.46 vs 30d -0.32) + REGIME_CONF_HIGH_MULT 0.50 already live (#313 prior art) · rider HIGH same sign-flip (7d +0.46 / 15T 86.7%) · ATR SL widening prior art REJECTED 2026-10-31 · rsi_drift guard measured-REJECTED by #406 · time-based changes BANNED. pump-chain+ kill RATIFIED awaiting T ack (34th run); warrior-sr-confirm+ kill verified holding (0 fills since 12-14).

**CHOP MANDATE — TRAIL-OR-NOTHING confirmed 407th run:**
- 7d: pm_trail 44T 95.5% **+2.42** vs atr_sl 16T 0% -1.79 / hard_max 11T 0% -1.13 / manual_sl 6T 0% -0.45 / guardian_orphan 5T 0% -0.05
- 30d: pm_trail 213T 95.8% **+11.90** · manual_trail 21T 81.0% +4.05 · atr_trail 13T 84.6% +2.04 vs atr_sl 65T 0% **-9.29** · hard_max 54T 0% -6.63 · manual_sl 29T 0% -3.04 — **every other exit family combined = -15.03**
- **The 30d edge is entirely arm-or-not: unarmed losers -19.99 vs armed losers -2.56.** hard_max_loss 54/54 unarmed; atr_sl_hit losers 56 unarmed -8.46 / 9 armed -0.83; cut-loser 9/9 unarmed.
- Arm rates 14d: ai-trader 76.5% (avg_mfe 1.289) · jup 59.5% · rider 58.2% · bb-squeeze 50% · pump-chain 47.1% (avg_mfe 0.856 — high MFE, low WR = giveback) · warrior 18.2% (killed).

**AUTOPSY 48h adverse-first (selfcheck PASS): 10 losers = 4 never-adverse / 3 recovered / 3 NEVER (SOL jup -0.09, W bb-squeeze -0.08, BTC ai-trader -0.02) → WRONG-SIDE REFUTED ~166th consecutive run** (#61 p=0.116, #84 t=-0.04). 14d n=97 = 14/66/17 = **17.5% structural never-recover baseline**. 24h 5 losers = 3 never-armed chop (BABY mfe 0.021 / ONDO 0.266 / CC 0.097) + 2 armed giveback (BTC mfe 0.906, BANANA mfe 0.811) — giveback already owned by open dispositions.

**SHADOW:** contrarian join RE-RAN 04:31Z (mandate) — rider|BELOW flip 37.0% n=327 do-NOT · pump-chain-|BELOW 74.7% n=155 flip profitable · token het chi2 rider p=4.8e-66 / pc- p=5.5e-06 = PER-TOKEN ONLY. floor join RE-RAN 04:31Z — n>=200 PASS (4130) but 30d same-sign FAIL = **NO-EDGE confirmed, CLOSE stands (CEO #4)**, fisher p=0.474. shadow_trader 04:31Z: every gate cohort avg-negative (COMBO-STALE -0.18, BTC-CRASH -0.19, VOL-GATE-0.0 -0.18) = gates earning keep; WRONG-SIDE table EMPTY; analyze-hml worst ema300-breakthrough+ 23.4% / tl-bounce+2 22.5%. oscillator ARCHIVED / wyckoff PENDING / rr ORPHANED = **3/6 usable**.

**AMPLIFY: 1 NEW** — all 6 n>=10 net>0 30d cells already owned (rider EXTREME VALIDATED net +1.58 · jup NORMAL remeasure 12-23 · bb-squeeze HIGH clonehunt 12-25 · atr-trend+ NORMAL early closed 12-15 · atr-trend- cells fee-fail · aitrader EXTREME SHORT 12-24), so this run attacked the un-owned axis: a validated cell whose volume is BLOCKED. Formal weekly **12-21**. **Flip-KPI MET this week** (LONG-BIAS-ABOVE_ENFORCE shadow→live 12-17).

**SESSION BRAIN 18 run-derived queries / 18 hits / 6 cited** — [volume-break cluster 2026-10-11] volume-buildup LONG-side fixes, SHORT exit config held · [exit asymmetry 2026-10-31] bare_source bypass suffix mismatch · [mfe exit 2026-10-31] stop widen saved +0.69 vs preempted winners -0.79 · [ugb_pt exit 2026-10-31] ATR SL widening NOT beneficial · [copy_trader yolo 2026-11-05] trail-arm block mechanics · [calwndar 2026-10-31] wyckoff invert-trap.

**CREATIVE (#407):**
1. **ARM-RATE FEATURE JOIN** — shadow telemetry joining entry-time features (15m momentum, volume_ratio, vol_regime, BTC agreement) to mfe>=0.40 arm outcome over 30d. NO prior arm-outcome join found. Zero behavior until a gate is CEO-labelled.
2. **DORMANT-VALIDATED-CELL WATCHDOG** — weekly fills/30d + blocked/30d per WINNER_CELLS_VALIDATED member; alert fills<5 AND blocked>10.
3. **jup stop-tuning = measured-REJECTED** — [mfe exit 10-31] saved +$0.69 vs preempted winners -$0.79; data/jup_hml_shadow_eval.json n=84 hml65/hml50 both REJECT. Logged so the -3.13 atr_sl number is never re-discovered as a new idea.

**SIDE-FIND (LOW): CLOSED 12-20 08:14Z (orchestrator)** — producers confirmed writing **brain/gate_shadow.db** (gate_shadow.py:67); data/gate_shadow.db was a 0-byte orphan (mtime 11-20) with zero references → deleted. data/gate_shadow_offset.txt still updates hourly (offset cursor, separate file, untouched). Clone-hunts must read **brain/shadow_trades.db** (247,635 rows, gate_blocked/gate_name).

**LAST-RUN VERIFY #406 ALL PASS:** r2v2 MOOT close holds (0 fills) · atrws KEEP holds (gate on) · pc-short-giveback still open 12-26 ✓ · both joins re-refreshed by #407 ✓ · constants EMPTY ✓ · lock absent ✓ · 0 pending checkpoints ✓ · #406's rsi_drift measured-rejection carried forward, not re-proposed ✓.

## READINESS (04:52Z)
- **1 open**: SOL SHORT jup_yolo_mirrored #17498 — bracketed SL 59.761 / TP 58.426, meta_rsi 69.7 — **HOLD by conditions** (exit/reassess only if BTC 1m closes above continuum EMA300 for 15-30m)
- watchdog steers: chop protocol (BTC 15m LONG_BIAS vs 4h SHORT_BIAS DISAGREE) — **UPHELD**, auto_executable=false
- regime: 15m LONG_BIAS vs 4h SHORT_BIAS **DISAGREE** · continuum BELOW (511 min) · volume LOW · flips p95 high-churn
- → **no fresh directional entries until a side sustains 15-30m WITH volume; trail-family first; size 0.25x (file truth)**

## WINDOWS (PG 04:35Z, gross)
| window | n | WR | gross |
|---|---|---|---|
| 24h | 13 | 61.5% | -0.26 |
| 7d | 97 | 50.5% | -0.82 |
| 14d | 206 | 48.5% | -2.82 |
| 30d | 492 | 53.7% | -3.13 |

## KILL SCREEN / AMPLIFY
- Kill screen **EMPTY of new** — pump-chain+ RATIFIED pending T-ack (34th run) · ai-trader-auto net +0.13 = monitor · warrior-sr-confirm+ killed 12-14 verified · r2v2 blacklisted
- Amplify **1 NEW**: `amplify-volume-buildup-high-short-clonehunt` (12-27) · formal weekly **12-21** · Flip-KPI **MET** (LONG-BIAS-ABOVE 12-17)
- **OPEN:** hotset-pin 12-21 · why-not 12-21 · kill-vacuum 12-22 · deferral BUILD 12-22 · **NS1 12-22 deadline at risk** · jup NORMAL 12-23 (adverse default CLOSE) · long-bias first-read 12-24 · aitrader-extreme-short 12-24 · rider-clonehunt 12-24 · exec-reconcile 12-24 · phantom-allow 12-25 · bbsqueeze clonehunt 12-25 · win-side-capture 12-25 · be-arm-peak 12-26 · grind-breakout 12-26 · unc-fam-TAT 12-26 · pc-short-giveback 12-26 · continuation clone-hunt 12-26 · **volume-buildup HIGH SHORT walk 12-27 (NEW)**

## QUEUE
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY** + flip-KPI + why-not
- **12-22:** kill-vacuum + confirmation-deferral BUILD + trigger-sweep + **NS1 GOAL DEADLINE**
- **12-23:** jup NORMAL re-measure — ADVERSE default CLOSE
- **12-24:** long-bias-above first-read + aitrader-extreme-short + rider-clonehunt + exec-reconcile-orphan-closes
- **12-25:** phantom-allow post-ship · bbsqueeze clonehunt · win-side-capture
- **12-26:** be-arm-peak · grind-breakout walk · unc-fam TAT · pc-short-giveback-watch · continuation clone-hunt
- **12-27:** volume-buildup HIGH SHORT blocked-cohort walk (NEW)
- **STANDING:** contrarian + floor joins NO producer (re-run by hand) · pump-chain+ T-ack

## CEO OWED
1. pump-chain+ T-ack (two-key, 34th run)
2. hotset-pin trial-enable-or-close (26d+, due 12-21)
3. manual_sl_hit 14d 9T −$0.93 = 100% ai-trader
4. **floor_admit verdict: fisher p=0.474 at n=4130 — NO-EDGE confirmed, recommend close**
5. **rr/pump-exit profit-lock study GO/NO-GO** (n=512 shadow giveback +1.103%)
6. **NS1 12-22 deadline at risk** (12-19 checkpoint FAILED both bars)
