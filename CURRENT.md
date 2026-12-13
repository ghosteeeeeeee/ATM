# CURRENT — daily-orchestrator run (2026-12-13 21:25 UTC) + brain_auditor #382 (20:56 UTC)

## READINESS
- **0 open** (watchdog 20:30Z: open_trades=[], health good) · session lock **ABSENT** · CEO_PROTECTED untouched · size-reduce **0.25x** (file truth) · registry **0 pending** · 0 new Tracebacks (3 in pipeline.log = 12-12 pending_order_monitor, rc=0 since) · constants diff vs HEAD **EMPTY** (this run edited only auto_1hr_prompt.md + a comment in signal_compactor.py; orchestrator run edited 0 constants)
- **DISK FIXED: 93% → 89% (13G free)** — orchestrator 21:10-21:19Z: price_history re-run #2 (−525MB, plan Execution Record #2) + journal vacuum (−833MB) + snapd disabled-revs/cache (−3.3G). Health-monitor disk WARN should clear next :58 run. Next gate df≥85% ~2 months.
- regime: 15m SHORT_BIAS vs 4h LONG_BIAS = **disagree → chop protocol** (steer-002 upheld: 0 open = correct) · vol NORMAL(now)/LOW(recent) · continuum AT · market_phase CALM

## WINDOWS (PG fresh 20:33Z — gross / fees / **net**)
| window | n | WR | gross | fees | **net** |
|---|---|---|---|---|---|
| 24h | 15 | 53.3% | +0.07 | 0.16 | **−0.09** |
| 7d | 84 | 44.0% | −2.49 | 0.94 | **−3.43** |
| 14d | 243 | 54.7% | −0.83 | 2.64 | **−3.47** |
| 30d | 505 | 53.9% | −0.71 | 6.20 | **−6.91** |

- **ARM 7d gross: armed-ish 33T 93.9% +1.95 vs other 51T 11.8% −4.44** — arm-gap still owns the book
- **14d exit families: ARMED-trail 106T 95.3% +6.23 · CHOP-hard_max 29T 0% −4.03 · armed-timeout 20T 35% −0.17** (mandate pattern reconfirmed)
- chop-bleed 5th+ consecutive ≥92% (per #381 series)

## RUN #382 HEADLINE — STATIC-BOOST-INERT SIDE-FIND ROOT-CAUSED AND PROCESS-FIXED
1. **Root cause (was carried MED-HIGH "CEO-owed" 10+ runs):** `signal_compactor._get_source_weight` checks `data/combo_weights.json` (self_learner auto-tune, 67 keys) FIRST; static `SIGNAL_SOURCE_WEIGHTS` is fallback only — of 67 combo keys just **7** match static (43 diverge, 17 have no static entry). Measured live 20:51Z: **rider 1.18** (static claims 1.5 = PHANTOM since the unpinned 12-06 boost) · **bb-squeeze 1.23** (static 1.3) · **warrior 0.5** (static 1.6 — auto correctly suppressing the loser) · **pump-chain 1.2 LIVE** (pinned, #348). The boost/boost-revert loop has been writing boosts and reverts to a dead store for combo-covered sources.
2. **SHIPPED (2 edits, zero trading-param change):** (a) `auto_1hr_prompt.md` 3c now REQUIRES a matching `PINNED_COMBO_WEIGHTS` entry on every boost AND every revert (clears the pin too), skips PHANTOM boosts in the revert clock, carries the liveness-verify one-liner; (b) rider static comment marked PHANTOM so hourly stops burning its NO-REVERT clock on a boost that never applied. Side-find closes.
3. **steer-001 warrior LONG — NO SHIP (bars fail, monitor owns):** fresh LONG all-time 39T 48.7% gross −2.01/net −2.30 · 30d 16T 31.3% −2.12 · 14d 12T 25% −2.02 · 7d 9T 22.2% −0.72. 14d kill bar n≥15 **FAIL (n=12)**; registered monitor `monitor-warrior-chop-neverarmed` (#365) threshold 14d n≥20 → **default NO CHANGE to 12-24**; all-time bar passes (sub-50, net<0) → **CEO one-key `WARRIOR_SR_CONFIRM_PLUS_ENABLED=False` stays on the table** (SHORT `warrior-sr-confirm-` 5T +0.27 untouched; if shipped: +2.28 net/30d recovered, 5 tiny winners +0.27 blocked). Wins cap +0.09 (all trail, tiny); losses avg −0.22 incl. two 12-01 HIGH-vol −0.69/−0.65.
4. **AMPLIFY: 0 NEW (saying why).** 30d n≥10 net>0 cells: rider EXTREME LONG (VALIDATED, clonehunt open) · atp NORMAL SHORT (CEO hold) · jup NORMAL LONG (remeasure open 12-23) · bb-squeeze HIGH LONG (watch open 12-16) · jup HIGH LONG (net-of-fee −0.11 = fee-victim, covered) · atr-trend− NORMAL SHORT (15T +0.41 gross BUT AVNT 88% of dollars + last-2-weeks negative + 7d −0.11 = fails same-sign/concentration). Type-(a) widen paths rejected/closed. Formal why-not owed **12-14**; Flip-KPI 0 this week.
5. **Last-run verify:** #380 rider shadow present (constants:3103 + compactor:3624), 0 lines = vol LOW (branch healthy) ✓ · #381 0-config run n/a ✓ · contrarian join re-ran 20:30:58Z (mandate) ✓ · floor join 12:32Z ✓ · recovery 48h n=13 = 2/7/4 NEVER, selfcheck PASS rc=0 ✓ · 14d selfcheck 101 losers = 6/79/16 = 15.8% structural never-recover ✓

## LOSING AUTOPSY (48h, adverse-first)
- n=13 = 2 never-adverse / 7 recovered / **4 NEVER** (GMX warrior LONG atr_sl, NEO/ME/GOAT rider never-armed chop) → wrong-side refuted **174th consecutive** (#61 p=0.116, #84 t=−0.04)
- 13 losers: 11 LONG (warrior 4, rider 4, jup 2, continuation 1) + guardian_orphan SHORT micro-exits ×2; 14d hard_max_loss 29T 0% = chop-never-armed class dominates

## SHADOW (3/6)
- **contrarian** 20:30:58Z: overall flip **48.0% n=5443** = blanket DO-NOT; per-signal only (rider chi2 p=6e-56)
- **floor** 12:32Z: floor_only 49.3% n=3736 vs always_admit 49.8% n=977 = **edge ZERO** → READY-VERDICT (CEO owes)
- **shadow_trader** 20:31Z: pm_trail +36,744 (100%) vs hard_max −49,913 (0%) = TRAIL-OR-NOTHING; all gates avg-neg = earning keep; trail_arm_timeout shadow n=2315 WR 52.7% avg −0.13
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED

## KILL SCREEN
- 14d sub-50 n≥15 net<0: **pump-chain+ 44T 36.4% −0.83 (killed 12-08, executed)** — only qualifier
- 30d: **r2v2-long3 19T 31.6% −1.19** — n=1 short of bar, whole-signal kill eval **12-20**
- warrior: 14d n=12 fails · all-time 39T passes → monitor 12-24 / CEO one-key

## QUEUE
- **12-14 FORMAL WEEKLY:** own-conclusions **T20 cf reconciliation** (blocks prearm both ways) + rider-clonehunt formal read (bar (i) FAIL expected: tok_n max 39<50) + prearm-20m shadow deadline + hotset-pin + arm-addon + pg-netted reconcile + **why-not + amplify screen + flip-KPI**
- **12-15:** long-mix-recheck (CEO) + feevictim + maker short-only pilot deadline + long maker scoped walk + ugb-bypass-hole
- **12-16:** bb-squeeze HIGH LONG watch deadline · **12-17:** long-bias-above FIRST READ (owns BULL_TREND LONG bleed) · **12-18:** long-btc-trans-shadow read
- **12-19:** capture-leaderboard giveback + atr-trend+ normal long early · **12-20:** r2v2 WHOLE-SIGNAL KILL + rider-high-vol enforce read · **12-23:** jup NORMAL LONG re-measure · **12-24:** warrior monitor (re-base unreachable 14d bar; #379 creative-1)
- **STANDING:** floor_admit verdict (edge zero) · slippage BUILD #1 · session_brain topic-index repair (19th) · win_capture join producer · pg-netted double-count bug · mtf_macd_tuner.db 712MB no-retention (next 85% review) · pong items 1-6 all CEO/backtest-gated (item 7 already fixed)

## CEO OWED
prearm — NO CHANGE, 12-14 T20 reconciliation first · floor_admit verdict (READY-FAIL) · slippage BUILD #1 · session_brain repair · **warrior LONG one-key disable (optional; monitor to 12-24)** · boost phantom history (rider 1.5 never landed — now marked; future boosts must pin)
