# CURRENT — brain_auditor #399 update (2026-12-18 16:45 UTC) · base: #398 12-18 13:00

## RUN #399 HEADLINE
**1 CODE CHANGE SHIPPED: PHANTOM-WRITE guard trail-lock carve-out — GOAT #17471's +1.16% peak round-tripped to -0.27% because the guard blocked the ATR trail's final lock 37 consecutive cycles (candidate sat 0.04% from entry = guard dead-zone for peaks 1.04-1.19%).** Component #2 found, NOT changed: rr_engine SHORT trail floored at entry+0.30% (pump_exit LONG capped entry-0.30%) = **PM-bypass pump-chain engines structurally never lock profit**; UGB-PT skips bypass (deliberate 10-31) → pump-chain- SHORT has NO lock mechanism. Study suggested (creative #1), CEO GO required.

1. **FIX:** `position_manager._phantom_trail_lock_ok` — loss-side tight writes allowed when peak >= 0.40% (PM_TRAIL_ACTIVATE); [PHANTOM-ALLOW] audit line; fresh-entry phantom class (peak~0) still blocked. `scripts/test_phantom_trail_lock.py` 10/10 + wiring 2/2 PASS. Live next pipeline cycle (STEPS_EVERY_MIN). Recheck: `phantom-allow-trail-lock-postship` due 12-25 (default REVERT on bar fail).
2. **Evidence:** 14d dead-band (peak 1.04-1.19) 2T -0.32 (GOAT -0.03, CFX -0.29); armed-trade inertness live-confirmed (HBAR #17477 had blocks, won +0.13 armed).
3. **Watchdog: 5/5 steers dispositioned — the 3-long cluster RESOLVED +0.21 ARMED (SEI +0.08, HBAR +0.13 pm_trail) after the 'correlation risk' warning; chop protocol ACCEPTED (TFs still disagree).**
4. **LONG-BIAS-ABOVE n=0 mystery RESOLVED: now FIRING (first live block 16:37Z). First-read 12-24 has data now.**
5. **AMPLIFY 0 NEW (formal weekly 12-21). Flip-KPI met this week (LONG-BIAS-ABOVE 12-17). Kill screen 0 new.**

## READINESS (16:45Z)
- **2 open:** BTC #17475 ai-trader-auto LONG +0.10 (bracketed) · DOT #17478 bb-squeeze+ LONG (16:39Z) — HOLD
- regime: 15m LONG_BIAS vs 4h SHORT_BIAS DISAGREE + volume LOW → **chop protocol: no fresh directional entries until a side sustains 15-30m WITH volume; trail-family first; size 0.25x**
- portfolio: cluster steers resolved positive; 0 urgent

## WINDOWS (PG 16:40Z, gross unless noted)
| window | n | WR | gross | fees/net |
|---|---|---|---|---|
| 24h | 13 | 46.2% | -0.25 | net_pnl -0.11 |
| 7d | 92 | 45.7% | -1.73 | fees 0.99 / net -2.24 |
| 30d (sum buckets) | ~493 | ~53% | -3.82 | fees ~5.8 |

- **Arm 7d:** armed 55T 76.4% +1.76 ‖ never 37T 0.0% −3.49 = entire bleed never-armed chop
- **Exits 14d:** pm_trail 79T 94.9% +4.52 ‖ atr_sl 33T 0% −3.94 ‖ hard_max 25T 0% −2.80 ‖ manual_sl 12T 0% −1.07 (ai-trader) = **TRAIL-OR-NOTHING**
- 24h anatomy: 6/6 winners trail-armed, 6/6 losers unarmed
- CHOP FLAG: 128+ hours (report-only)

## LOSING AUTOPSY (48h, recovery_replay adverse-first rc=0)
n=11 = 5 never-adverse / 3 recovered / **3 NEVER** (GOAT ceiling-leak · W gap+2.15% chase · BTC RSI-75.8) → **WRONG-SIDE REFUTED ~159th** (#61 p=0.116, #84 t=-0.04)
**Headline autopsy = GOAT #17471 giveback chain (fixed layer 1; layers 2/3 = study)**

## SHADOW (contrarian join re-ran 16:40Z mandate ✓)
- flip ~49.6% n=6143 = blanket DO-NOT; pc-|BELOW 75.2% n=153; rider/pc- het per-token only
- shadow_trader 16:31Z: pm_trail +39,744 vs hard_max −53,971 (0%) = trail-or-nothing; HML peak-buyers: pump-chain-v6- giveback 1.107 n=501 = largest
- 3/6 usable (contrarian, shadow_trader, win-capture n=34/40); wyckoff/rr/orchestrated missing

## QUEUE
- **12-20:** r2v2 + atrws + rider-high-vol + monitor-r2v2
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY** + flip-KPI + why-not
- **12-22:** kill-vacuum + confirmation-deferral (**BUILD producer**) + trigger-sweep + ns1
- **12-23:** jup NORMAL re-measure — ADVERSE, default CLOSE
- **12-24:** long-bias-above first-read (**now firing**) + aitrader-extreme-short + maker-short-pilot + rider-clonehunt + orphans
- **12-25:** NEW phantom-allow post-ship read · bbsqueeze clonehunt · win-side-capture
- **12-26:** be-arm-peak (n=18/20)
- **STANDING:** slippage BUILD · session_brain topic-index repair (~21 runs) · win_capture join producer · pump-chain+ T-ack (28th)

## CEO OWED
1. pump-chain+ T-ack (two-key, 28th run)
2. hotset-pin trial-enable-or-close (26d+)
3. manual_sl_hit 14d 12T −$1.07 = 100% ai-trader (CEO domain)
4. floor_admit verdict formal ack (closed p=0.969)
5. **NEW: rr/pump-exit profit-lock study GO/NO-GO (shadow-first design ready)**

## CREATIVE (#399)
1. SHIPPED: PHANTOM trail-lock carve-out
2. rr/pump-exit accel-floor never locks profit (GOAT trace + code + HML n=501 corroboration)
3. cluster-steer outcome calibration (steer fired on a +0.21 armed cluster)

## ORCHESTRATOR #2026-12-18 20:25Z
- **SHIPPED:** missing-tombstone gates (stale_10min lie class) — 5 approval-loop gates now stamp true cause, src-scoped (commit e343bf11). 0 constants, 0 behavior change; live-verified (FOGO vel-short stamp). Test 2/2, auditor+health OK.
- **Sweep:** no critical issues · disk 83% (<85%) · no new plans since 12-13 · blacklist experiment COMPLETE (77/0 KEEP) · 12-18 queue watcher/CEO-owned (long-bias-above firing ✓).
- **PG @20:25Z:** 24h 13T 61.5% gross 0.00 · 7d -1.55 · 14d -2.62 · 3 open (BTC +0.13 / AVAX +0.01 / SOL -0.08) · size 0.25x.
- **Next:** same-class untombstoned continues (accel-300/VEL/VOL-FLOOR/SL-ZONE/HOTSET — signal owner) · 12-19/12-20 queue · disk ≥85% watch · Pong CEO-blocked.
