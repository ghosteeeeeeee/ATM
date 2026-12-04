# Independent verdict — the break trade (#17227) as a replicable process

**Auditor:** own-conclusions-break-trade (fresh-eyes, no priming beyond the brief)
**Run at:** 2026-12-04T1708Z (UTC)
**Confidence key:** HIGH = my own query/reproduction, reproducible; MEDIUM = derived from code + logs, single pass; LOW = could not reproduce.

## Sources I actually queried (nobody else's numbers reused)

- PostgreSQL `trades` (`scripts/brain.get_db_connection`), `open_time >= '2026-11-24'` → 194 trades; BTC slice → 28 trades.
- `data/candles.db` (sqlite ro URI), BTC `candles_1m/1h` for leg structure + RSI(14) recomputed from closes at each fill timestamp.
- `data/pending_orders.json` + `data/pending_orders_state.json` (order configs, `§17 re-level` note trails, rung statuses).
- `logs/trade-watchdog.log`, `logs/pipeline.log` (rotated 2026-12-04 00:08 → `logs/archive/pipeline.log.20261204000803.gz`), `logs/signal-compactor.log` (gate blocks, covers 12-03 00:18 → now).
- Code (grep-first, then read the relevant functions): `scripts/auto_trader.py` (`_band_clamp`, `_ladder_keeper` §17 pre-pass, `tweak_structure_fixed` R1), `scripts/trade_watchdog.py` (`_rip_climax_defer`, retest/escape state machine `_momentum_confirm`, `_execute_pending_order_impl` cmd build), `scripts/brain.py` (`add_trade` prearmed knife/floor skip), `scripts/position_manager.py` (`structure_governed`, `manual_trail_hit` labeling), `scripts/manual_exit_manager.py` (`dynamic_sl is False → BE-lock/trail return False`), `scripts/hermes_constants.py` (`BRACKET_MIN_NEAR_PCT=1.0`, `BRACKET_MAX_FAR_PCT=2.0`, `OVERSOLD_SHORT_RSI_MAX=35`, `SHORT_RSI_HARD_FLOOR=45`), `skills/shared/full-analysis/SKILL.md` §16/§17, `skills/shared/manual-trade-override/SKILL.md` rules 12–14, `AGENTS.md`.

## The fab trade, re-derived from my own queries

| field | my value | source |
|---|---|---|
| id / signal | 17227 / ai-trader-auto, 10x, $11.10 | trades |
| entry / exit | 57,331.00 → 52,649.00 (05:42:10 → 13:48:49 UTC 12-03) | trades |
| hold | 8h06m39s (≈ "8h07m" ✓) | computed |
| pnl | +$0.94 gross, −$0.0103 fee → **+$0.93 net** | trades |
| price move | 8.167% → ×10 lev = **+81.67%** on margin ✓ | computed |
| exit_reason | manual_trail_hit; final stop 52,601.457 | trades |
| MFE / MAE | 11.1746% / 0.4561% | trades |
| capture | 8.167 / 11.175 = **73.1% of MFE** ✓ | computed |
| armed rung | btc-auto-ladder-1795261166, trigger **58,000**, entry_style `retest`, `dynamic_sl:false`, SL 64,240, TP 55,335 | pending_orders.json |
| exec line | `BTC short 11.10 58000 --real --signal ai-trader-auto ... --sl 64240 --target 55335 --force --prearmed` @ 05:41:53 | trade-watchdog.log:996055 |
| 1m RSI at fill | **29.08** (5m 20.98, 15m 14.47, 1h 36.14) | my RSI recompute on candles_1m |
| micro-structure | 05:15–05:41: stair-step down 58,632 → 57,400 (−2.1% in 26 min), only a 05:30 blip +0.8%; no bounce | candles_1m |

## Trade classification — MY rules (objective, from `trades` columns only)

Definitions (stated before looking at outcomes, applied mechanically to all 194):

- **RIDE (clean-break ride):** pnl > 0 AND hold ≥ 1h AND MFE ≥ 0.75% — went to work and stayed.
- **WICK (chop/wick-in loss):** pnl ≤ 0 AND MAE ≥ 0.6% AND MFE ≤ 0.8×MAE AND hold ≤ 4h — got wicked, the trade never worked.
- **FADE-BACK:** pnl < 0 AND MFE ≥ 0.75% AND MFE > MAE — worked first, handed it all back (exit/trail failure, not entry failure).
- **SCRATCH:** everything else (churn: small wins and losses with flat MFE/MAE shapes).

**Result (10 days, all coins, n=194):**

| class | n | net pnl$ |
|---|---|---|
| RIDE | 16 | **+2.20** |
| WICK | 47 | **−5.75** |
| FADE-BACK | 2 | −0.12 |
| SCRATCH | 129 | +3.91 |
| **TOTAL** | **194** | **+0.24 gross / −1.87 net-of-fees** |

Headline: the entire 10-day book is +$0.24 GROSS and **−$1.87 NET**. Every dollar of gross comes from the 16 RIDEs; the 47 WICKs give back −$5.75 of it. The chop class is the bleed, exactly as the CEO suspects — and it is an **entry-quality** bleed (WICK = entry shape), not an exit problem.

BTC slice (n=28): +0.50 gross / **+0.21 net**. ai-trader-auto ladder cohort incl. hedges (n=10): **+0.47 net** — i.e. the ladder cohort is the only BTC pocket that is net-positive over the window, and it is positive on the back of ONE trade.

Post-fab-exit window: `close_time > 2026-12-03 13:48:49` → **39 trades, +$0.65 gross, +$0.24 net** (this window *includes #17227 itself*). Strictly after the fab close (`> 13:48:49.767331`) → **38 trades, −$0.29 gross, −$0.69 net**.

The full per-trade classification table is at the end of this file.


## Claims under audit

### C1 — "the retest rung was armed above the path of an in-progress leg (trigger 58,000) so the crash came to it, and `--prearmed` let it fill at 1m-RSI 29.1 which the signal path's knife/floor would have blocked"
**Verdict: AGREE (one correction to the mechanism). Confidence: HIGH.**

Evidence I ran:
- Exec line exists verbatim: `AUTO-EXEC pending order btc-auto-ladder-1795261166: BTC short 11.10 58000 --real ... --force --prearmed` at 2026-12-03 05:41:53 (`trade-watchdog.log:996055`), opened #17227 at 05:42:10.
- Trigger 58,000 verified in `pending_orders.json`; `entry_style: retest`, `dynamic_sl: false`, `serial: true`.
- 1m RSI at fill = **29.08** (my own Wilder computation on `candles_1m`) — claim's "29.1" ✓.
- Both brain gates would have blocked it: knife `OVERSOLD_SHORT_RSI_MAX = 35` and `SHORT_RSI_HARD_FLOOR = 45`; fill-time RSI 29.08 < 35, and every timeframe except 1h (36.14) is also < 45. `brain.py add_trade` skips exactly these two gates for `prearmed=True` (verified in source, `brain.py:472-480`).
- The crash really did come to the level: price crossed 58,000 for the first time at 05:23 (1m), after trading 58,666–59,610 all night; the rung was ~1.0–1.3% under the pre-crash price.

**Correction (mechanism, not outcome):** the rung was not a one-shot "armed above the path" placement — it was **band-re-leveled every 30 minutes for 12 days** (note trail: `57321 → … → 58000 (2026-12-03 05:11 UTC)`, ~40 `§17 re-level` entries). Its position above the crash path is a §17 artifact: `BRACKET_MIN_NEAR_PCT=1.0` kept it 1–2% under price, and at 05:11 that clamp put it at 58,000, just below the 58,666 consolidation floor. Also: the keeper's **last** re-level `58000 → 56750 (2026-12-03 05:41 UTC)` lost a race with the executor — the fill used 58,000. And the fill was 18 minutes after the first cross: the rung qualified through the escape/E1 path (`entry_style: retest` first-break never fills; price ran past it and never reclaimed), not a completed reclaim+re-cross. RIP-CLIMAX deferred the fill once at 05:40:08 (z-tier STRONG_NEG), filled 105 s later.

### C2 — "the §17 band rule (nearest rung 1–2% from price) places shorts in the V-bounce kill zone after a capitulation low; #17237 (52,750) and #17259 (51,750) are the proof; fix = anchor the nearest rung at prior swing structure during an active leg, band-exempt"
**Verdict: PARTIAL. Confidence: HIGH on the mechanism, HIGH that the proposed fix does NOT cover both trades.**

Verified:
- #17237's rung (btc-auto-ladder-1795241362) note trail, verbatim from `pending_orders.json`: `51000 → 52500 (14:11) → 52750 (14:41)` on 12-03, then **filled 14:50:55** = the band chased price *up* during the bounce off the 50,855 low (12:00 hour) and parked the short 1–2% under the then-price. Entry 52,485, stop 54,192, exit −$0.40, MFE 0.19 / MAE 3.55 → a textbook WICK: at fill, price was **+5.8% off the low** (50,855 → 53,798 high) in a pullback, 1m RSI 34.35, 1h RSI 21.6. The watchdog's own deep_analysis says the 1m held above continuum EMA300 with a bull linreg — shorting a live bounce.
- #17259's rung (btc-auto-ladder-1796310713): armed 12-03 15:11 **already band-clamped** (`sl1h−60 = 50795 → band-clamped 51750`), last re-level `51000 → 51750 (12-04 06:42)`, filled 07:02:50 at 51,204. Band placement confirmed.
- So yes: the band rule is what put both shorts at fresh-low distance.

But C2's framing is wrong in two ways:
1. **Quotes triggers as entries.** Actual fills: #17237 = 52,485 (trigger 52,750), #17259 = 51,204 (trigger 51,750).
2. **#17259 was not an entry-in-the-bounce loss.** It entered *with* the leg and ran **MFE +2.07%** (price fell to 50,100 — a fresh multi-day low) before the 50k bounce brought it back. It lost because the stop never turned profit-side: final stop 51,519.77 = **0.6% above entry** for the whole 3.41h hold → exit −$0.08. That is an exit/trail failure (R1 structure-lag steps 30-min and one swing behind), not a placement failure. Fixing §17 anchoring would not have saved it; my Rule 9 (profit floor) does.
   Only #17237 is the "short placed in the V-bounce kill zone" — and for that one the fix direction (structure anchor / band-exempt during an active leg) is correct: `auto_trader._ladder_keeper` already skips `band_exempt` rungs (auto_trader.py:992), so the fix is "auto-set band_exempt while the leg is active", i.e. a small change, not new machinery.

### C3 — "the exit worked because the manual structure trail (rule 14) overrode the target profile (log says 'trail profile bridged [dynamic_sl]'), capturing 73% of MFE before the bounce"
**Verdict: PARTIAL. Outcome ✓, cited evidence ✗. Confidence: HIGH.**

Verified outcome:
- Capture 8.167% / 11.175% MFE = **73.1%** ✓; exit 52,649 with final stop 52,601.457 → `manual_trail_hit`.
- The TP (55,335) did **not** close the trade even though price passed it (~08:50) → `position_manager.structure_governed()` = `manual_exit_manager.is_managed_signal('ai-trader-auto')` suppresses `atr_tp_hit` for managed stop-bearing trades (position_manager.py:192-212, 654-666). Target = validation-only ✓.
- manual-trade-override rule 14 does exist (`SKILL.md:444` — "Stay in until a STOP moves you — profit-locks never close ladder trades", exits drawdown-driven only) — consistent with the outcome.

Where the claim is wrong:
- **`trail profile bridged ['dynamic_sl']` is an OPEN-time line, not an exit event** (`trade_watchdog.py:2449`, logged 05:42:10 while the trade was being opened). It records the order's profile keys being copied into manual_exit_manager state.
- More importantly, `dynamic_sl: false` means manual_exit_manager's BE-lock + tiered giveback trail **are switched off** (`manual_exit_manager.py:196: if st.get('dynamic_sl') is False: return False`). The actor that moved 64,240 → 52,601 is **`auto_trader.tweak_structure_fixed` R1** — the 15m-zigzag structure-lag trail (one swing behind, 30-min cycles), which for ladder orders is the *sole* stop authority. So the exit was the structure-lag trail + suppressed TP, not the "trail profile" and not a "rule-14 trail" object (rule 14 is doctrine, not code).

### C4 — "the post-crash churn (39 trades, net +0.24 since the fab exit) is the chop getting caught — and RSI-45 floor burns + BANANA knife blocks (24 + 366 since the exit) are the signal path refusing the same trade the ladder took"
**Verdict: PARTIAL — the trade count reproduces exactly, the gate counts do not reproduce, and the inference is only half right. Confidence: HIGH on my counts, LOW on the claim's 24/366.**

- "39 trades, net +0.24" reproduces **exactly**: `count=39, gross=0.65, net-of-fee=0.24` for `close_time > '2026-12-03 13:48:49'`. **But that window includes #17227 itself** (its close_time is 13:48:49.767). Strictly after the fab close: **38 trades, −$0.29 gross, −$0.69 net**. The chop thesis is *stronger* than claimed: the post-exit book is net-negative; +0.24 is the fab win bleeding through the window boundary.
- Gate counts I could not reproduce as "24 + 366". My counts since 2026-12-03 13:48:49:
  - `logs/signal-compactor.log` (authoritative gate log, covers the whole window): **261 BTC knife blocks** (`[SHORT-RSI-FLOOR] BTC: SHORT blocked — RSI x < 35 (knife — BANANA lesson…`, all distinct minutes) and **1,102 knife blocks all-token**.
  - BTC `[SHORT-RSI-HARD-FLOOR]` lines (<45): **289** (these are WOULD-BLOCK shadow lines).
  - Exec-time refusals `RSI hard floor: … < 45` in `logs/pipeline.log`: 24 lines — but that log only starts 2026-12-04 00:08 (rotated), each event echoed twice. So "24" is plausibly this Dec-4-only, un-deduped count; "366" matches no cut I tried (261 BTC knife since exit / 424 BTC knife since 12-03 00:18 / 1,102 all-token / 632 all-token unique-minutes). **Do not cite 24 + 366 as verified.**
- Substance: TRUE. The signal path blocks exactly the entry class the ladder took — BTC SHORT at 1m RSI 23–34 (e.g. `BTC: SHORT blocked — RSI 28.1 < 35` at 12-03 17:21) — because every pending-order ladder fill goes through `--prearmed` which skips precisely those two gates.
- Inference: only HALF supported. "The signal path is refusing a trade we should take" rests on n=3 prearmed oversold BTC shorts (+0.94, −0.40, −0.08 = +$0.46). The knife band is documented net-negative at population scale (constants: 30d RSI<35 NORMAL = 20T −0.32; 45-floor reverted to 45 after a pre-registered trigger hit). One trade does not flip that. What IS demonstrated: the *placement + structure-trail* context is what made the oversold short work, not the oversold RSI itself.

## MY REPLICABLE PROCESS — "Arm → Wait → Break → Ride" (both sides)

Design rules 1–6 are what the data says separated the 16 RIDEs from the 47 WICKs (and #17227 from #17237/#17259). Column: **ALREADY EXISTS** vs **NEEDS BUILDING**.

**SETUP (patience — no setup, no trade)**

1. **Market entries are forbidden for this class.** A position exists only if an armed rung crosses. One rung per side (`serial:true`), keeper replenishes when none is within 3·ATR1h. If nothing is armed, sit flat. — *EXISTS (`_ladder_keeper`, serial, reach check).* This is the "patience" rule made mechanical: #17227's rung existed 12 days before it paid.

2. **Placement = beyond the structure, not near the price.** Short rung sits below the lowest low of the consolidation the leg is breaking (1h major floor −60 as today), long rung above the highest high. It is only reachable by a genuine break. — *EXISTS as the derivation;* **NEEDS BUILDING (small): freeze §17 re-level during an active leg.** While the leg is active (spike_state ≠ none, or 1h range ≥1.5×ATR1h, or |continuum z| ≥ 2), the nearest rung per side gets `band_exempt` — the keeper already skips band-exempt rungs (auto_trader.py:992), so this is a flag write, not new logic. This kills the #17237 pattern (re-level 51,000→52,500→52,750 chasing the bounce) while keeping §17's wick protection in quiet tape.

**JUMP-IN (the fill gates, all must be true)**

3. **Displacement fill only:** first break never fills (`retest` state machine), fill requires E1 confirmed displacement or the 0.5% straight-line escape — *EXISTS*.

4. **No climax chase:** RIP-CLIMAX deferral stays (RSI-divergence / creek-zone / z-tier STRONG) — *EXISTS*.

5. **NEW anti-bounce gate (the #17237 killer):** block a SHORT fill if, in the last 60 minutes, price has already retraced **≥1.0% off the extreme low** and the 1m close is back above the 1m EMA300 (mirror for LONG: ≥1.0% off the high, 1m below EMA300). Rationale from my candle data: at the fab fill price was still *making* the low (stair-step down, lower highs every bar, −2.1%/26min); at #17237's fill price was **+5.8% off the low** with 1m above EMA300 (watchdog's own read). — **NEEDS BUILDING**; ship via `automatic-implementation` shadow (7d would-fill/would-block) before enforce.

6. **What says "chop, stay out":** rules 3–5 + existing heat cap (MAX_PORTFOLIO_HEAT 0.15), MAX_OPEN_POSITIONS, no netting against an open opposite, add-to-winners only, one rung per cycle — *EXISTS (`trade_watchdog` fill gates)*. Nothing in the rules ever chases: the level is pre-placed or it doesn't trade.

**SIZE**

7. **$11.10 base at 10x, one position per side; add only while the open trade is green.** Equal on both sides (`_side_mult` = 1.0) — *EXISTS*. No sizing changes in v1 (n=1 winner is not a sizing signal).

**EXIT**

8. **Structure trail, TP suppressed — the exact thing that captured 73%:** `dynamic_sl:false` → `auto_trader.tweak_structure_fixed` R1 (15m zigzag, one swing behind, favorable steps only, never chases an adverse swing) + `structure_governed` TP suppression (target = validation-only, never an exit) — *EXISTS, no change*.

9. **NEW profit floor (the #17259 killer):** once MFE ≥ **1.5%**, the stop may not remain on the risk side of entry — ratchet the stop to entry at worst. #17259 rode +2.07% and exited −0.08 with the stop parked 0.6% above entry the whole hold. This rule converts that class into a scratch and cannot touch the fab class (it never returned to entry after +1.5%). Threshold deliberately ≥1.5% (not the 0.10% BE-lock) so legitimate structure retests inside the first 1.5% still breathe — that breathing room is the whole reason `dynamic_sl:false` exists. — **NEEDS BUILDING** (one clamp inside R1, ~5 lines + constant in `hermes_constants.py`).

10. **Audit the class, don't guess it:** log, at every ladder fill, the four numbers that separated winner from loser here — 1m RSI at fill, % off the 60-minute extreme, distance to the nearest prior swing, and whether §17 re-leveled the rung in the last 60 min — into `_signal_metadata`. All computable from data already on disk. — **NEEDS BUILDING (small).** Then re-run this classification (RIDE/WICK/FADE-BACK/SCRATCH) weekly; the process is "replicable" only while RIDE net stays positive and WICK stays below it.

### What I explicitly did NOT propose
- No new RSI-at-entry block. The fab trade entered at 1m RSI 29.1 and won; §16's "low-likelihood" flag is a size/context note, and the knife/floor gates already protect the signal path. Blocking oversold entries in this class would have blocked the only big winner (n=3, but that is precisely the point: the discriminator is bounce-vs-break, not RSI level).
- No re-tune of §17's 1–2% band for quiet tape — it exists to kill wick-grade placements and works; only the active-leg freeze is proposed.

## Limitations (honesty)
- n=1 for the "clean break" winner. Everything about RIDE-vs-WICK rests on 16 rides / 47 wicks over 10 days, and the fab trade specifically is a sample of one. Rules 5 and 9 are mechanisms derived from two concrete failure traces (#17237, #17259), not from a statistically validated cohort — that is why both are marked shadow-first.
- The claim's "24 + 366" gate counts are unreproducible from my cuts; see C4.
- Log rotation (pipeline.log restarted 12-04 00:08) limits any pre-12-04 line-level counting to the archive gz, which I used where needed.
- I did not re-run the pipeline or place/modify any orders.


## Appendix — full classification table (n=194, open_time >= 2026-11-24, my rules applied mechanically)

| id | open(UTC) | tok | dir | signal | pnl$ | MFE% | MAE% | hold_h | exit | class |
|---|---|---|---|---|---|---|---|---|---|---|
| 17078 | 11-24 00:12 | IMX | SHORT | atr-trend- | -0.11 | -0.04 | 0.64 | 0.94 | hard_max_loss | WICK |
| 17079 | 11-24 01:34 | ETC | LONG | r2v2-long3 | -0.12 | 0.08 | 0.79 | 0.48 | hard_max_loss | WICK |
| 17080 | 11-24 01:47 | BABY | LONG | pump-chain+ | +0.05 | 1.55 | 0.66 | 1.10 | atr_trail_hit | RIDE |
| 17081 | 11-24 03:24 | BTC | SHORT | ai-trader-auto | -0.04 | 0.75 | 1.42 | 8.33 | manual_sl_hit | SCRATCH |
| 17082 | 11-24 03:24 | BTC | LONG | ai-trader-auto-hedge | +0.09 | 1.43 | 0.02 | 1.58 | manual_trail_hit | RIDE |
| 17083 | 11-24 03:25 | BTC | SHORT | ai-trader-auto | -0.04 | 0.75 | 1.42 | 8.31 | manual_sl_hit | SCRATCH |
| 17084 | 11-24 03:25 | BTC | LONG | ai-trader-auto-hedge | +0.07 | 1.24 | 0.03 | 1.56 | manual_trail_hit | RIDE |
| 17085 | 11-24 07:25 | SOL | LONG | jup_yolo_mirrored | -0.17 | 0.02 | 0.75 | 1.11 | atr_sl_hit | WICK |
| 17086 | 11-24 09:55 | BABY | LONG | pump-chain+ | +0.03 | 1.57 | 0.07 | 0.21 | atr_trail_hit | SCRATCH |
| 17087 | 11-24 11:47 | SUSHI | SHORT | atr-trend- | +0.06 | 0.91 | 0.74 | 1.46 | profit-monster-trail | RIDE |
| 17088 | 11-24 11:49 | LTC | LONG | btc-pump-rider+ | -0.09 | 0.29 | 0.68 | 0.65 | hard_max_loss | WICK |
| 17089 | 11-24 11:49 | ICP | LONG | btc-pump-rider+ | -0.09 | 0.38 | 0.80 | 0.93 | hard_max_loss | WICK |
| 17090 | 11-24 14:07 | GMX | LONG | bb-squeeze+ | -0.01 | 0.55 | 0.21 | 0.42 | profit-monster-trail | SCRATCH |
| 17091 | 11-24 14:27 | STX | SHORT | atr-trend- | -0.01 | 0.43 | 16.43 | 0.16 | profit-monster-trail | WICK |
| 17092 | 11-24 14:33 | RESOLV | LONG | atr-trend+ | +0.04 | 0.62 | 0.00 | 0.35 | profit-monster-trail | SCRATCH |
| 17093 | 11-24 20:52 | SOL | SHORT | jup_yolo_mirrored | +0.05 | 0.43 | 0.05 | 0.43 | profit-monster-trail | SCRATCH |
| 17094 | 11-25 03:05 | HYPE | SHORT | jup_yolo_mirrored | -0.10 | 0.00 | 0.84 | 0.25 | atr_sl_hit | WICK |
| 17095 | 11-25 03:17 | GMT | SHORT | atr-trend- | +0.03 | 0.57 | 0.39 | 0.70 | profit-monster-trail | SCRATCH |
| 17096 | 11-25 04:17 | DYDX | SHORT | atr-trend- | +0.02 | 0.67 | 0.32 | 0.60 | profit-monster-trail | SCRATCH |
| 17097 | 11-25 04:57 | ICP | SHORT | atr-trend- | +0.02 | 0.45 | 0.15 | 0.85 | profit-monster-trail | SCRATCH |
| 17098 | 11-25 09:07 | BTC | SHORT | jup_yolo_mirrored | +0.03 | 0.40 | 0.01 | 0.32 | mfe_exit | SCRATCH |
| 17099 | 11-25 15:08 | BTC | SHORT | jup_yolo_mirrored | +0.03 | 0.50 | 0.04 | 0.17 | mfe_exit | SCRATCH |
| 17100 | 11-25 15:15 | XPL | LONG | btc-pump-rider+ | +0.01 | 0.38 | 0.28 | 0.22 | profit-monster-trail | SCRATCH |
| 17101 | 11-25 16:15 | BABY | LONG | btc-pump-rider+ | +0.01 | 0.37 | 0.50 | 0.22 | profit-monster-trail | SCRATCH |
| 17102 | 11-25 16:28 | TURBO | SHORT | atr-trend- | -0.12 | 0.37 | 0.73 | 0.57 | atr_sl_hit | WICK |
| 17103 | 11-25 16:30 | AIXBT | LONG | pump-chain+ | -0.15 | -0.05 | 0.81 | 0.15 | atr_sl_hit | WICK |
| 17104 | 11-25 17:07 | GMT | LONG | pump-chain+ | +0.21 | 2.74 | 0.26 | 2.83 | pump_exit_dead_money | RIDE |
| 17105 | 11-25 17:30 | BABY | LONG | btc-pump-rider+ | +0.07 | 0.78 | 0.10 | 0.26 | profit-monster-trail | SCRATCH |
| 17106 | 11-25 17:33 | HBAR | LONG | btc-pump-rider+ | +0.09 | 1.02 | 0.02 | 0.21 | profit-monster-trail | SCRATCH |
| 17107 | 11-25 17:38 | SAND | LONG | btc-pump-rider+ | +0.07 | 0.78 | -0.04 | 0.14 | profit-monster-trail | SCRATCH |
| 17108 | 11-25 21:22 | BTC | LONG | continuum-osc+,jup_yol | +0.02 | 0.35 | 0.00 | 0.13 | mfe_exit | SCRATCH |
| 17109 | 11-25 21:29 | ME | LONG | btc-pump-rider+ | +0.10 | 1.03 | 0.30 | 1.49 | profit-monster-trail | RIDE |
| 17110 | 11-26 00:08 | STABLE | LONG | atr-trend+ | +0.02 | 0.50 | 0.63 | 1.47 | profit-monster-trail | SCRATCH |
| 17111 | 11-26 00:19 | ETH | LONG | jup-liq+ | -0.10 | -0.02 | 0.87 | 0.47 | hard_max_loss | WICK |
| 17112 | 11-26 00:22 | XPL | LONG | r2v2-long3 | +0.01 | 0.40 | 0.64 | 1.95 | profit-monster-trail | SCRATCH |
| 17113 | 11-26 00:38 | CRV | LONG | btc-pump-rider+ | +0.01 | 0.64 | 0.20 | 0.44 | profit-monster-trail | SCRATCH |
| 17114 | 11-26 00:52 | BTC | LONG | continuum-trend+ | +0.02 | 0.43 | 0.06 | 0.24 | profit-monster-trail | SCRATCH |
| 17115 | 11-26 00:59 | INJ | LONG | pump-chain+ | +0.18 | 3.41 | 0.14 | 1.91 | atr_trail_hit | RIDE |
| 17116 | 11-26 01:09 | BTC | LONG | continuum-osc+ | +0.04 | 0.80 | 0.39 | 8.02 | UNIVERSAL_MAX_HOLD | RIDE |
| 17117 | 11-26 03:47 | SOL | LONG | jup_yolo_mirrored | -0.15 | 0.21 | 0.71 | 2.27 | atr_sl_hit | WICK |
| 17118 | 11-26 04:32 | GMX | LONG | atr-trend+ | +0.02 | 0.25 | 0.07 | 0.51 | profit-monster-trail | SCRATCH |
| 17119 | 11-26 08:24 | WLFI | SHORT | atr-trend- | +0.04 | 0.62 | 0.00 | 1.06 | profit-monster-trail | SCRATCH |
| 17120 | 11-26 08:43 | CASHCAT | LONG | r2v2-long3 | -0.20 | 0.16 | 0.90 | 0.56 | atr_sl_hit | WICK |
| 17121 | 11-26 09:02 | BABY | LONG | pump-chain+ | -0.13 | 0.20 | 0.78 | 0.27 | atr_sl_hit | WICK |
| 17122 | 11-26 09:19 | BTC | LONG | continuum-osc+ | -0.04 | 0.19 | 0.19 | 1.33 | atr_sl_hit | SCRATCH |
| 17123 | 11-26 17:09 | BTC | SHORT | continuum-osc- | -0.07 | 0.36 | 0.60 | 4.43 | atr_sl_hit | SCRATCH |
| 17124 | 11-26 17:22 | STABLE | LONG | atr-trend+ | +0.31 | 2.72 | 0.12 | 0.47 | hard_tp | SCRATCH |
| 17125 | 11-26 17:33 | SOL | LONG | jup_yolo_mirrored | +0.07 | 0.57 | 0.25 | 1.08 | profit-monster-trail | SCRATCH |
| 17126 | 11-26 18:30 | ONDO | LONG | bb-squeeze+ | +0.04 | 0.50 | 0.16 | 0.95 | profit-monster-trail | SCRATCH |
| 17127 | 11-26 18:30 | LDO | LONG | bb-squeeze+ | +0.01 | 0.24 | 0.63 | 1.03 | trail_arm_timeout | SCRATCH |
| 17128 | 11-26 18:31 | ADA | LONG | bb-squeeze+ | +0.02 | 0.45 | 0.21 | 0.62 | profit-monster-trail | SCRATCH |
| 17129 | 11-26 20:13 | STABLE | LONG | bb-squeeze+ | +0.03 | 0.91 | 0.43 | 0.37 | profit-monster-trail | SCRATCH |
| 17130 | 11-26 22:07 | XPL | LONG | atr-trend+ | -0.17 | 0.12 | 0.94 | 1.09 | hard_max_loss | WICK |
| 17131 | 11-26 22:12 | BABY | LONG | atr-trend+ | -0.25 | 0.11 | 0.83 | 0.78 | atr_sl_hit | WICK |
| 17132 | 11-26 22:42 | STABLE | LONG | atr-trend+ | +0.04 | 1.02 | 0.02 | 0.68 | profit-monster-trail | SCRATCH |
| 17133 | 11-27 04:33 | BTC | LONG | continuum-osc+ | +0.01 | 1.12 | 0.14 | 8.00 | UNIVERSAL_MAX_HOLD | RIDE |
| 17134 | 11-27 08:34 | SOL | LONG | jup_yolo_mirrored | +0.05 | 0.52 | 0.09 | 0.54 | profit-monster-trail | SCRATCH |
| 17135 | 11-27 08:44 | CFX | LONG | atr-trend+ | +0.02 | 0.40 | 0.40 | 1.62 | profit-monster-trail | SCRATCH |
| 17136 | 11-27 11:47 | GRASS | LONG | warrior-sr-confirm+ | +0.09 | 1.14 | 0.02 | 0.40 | profit-monster-trail | SCRATCH |
| 17137 | 11-27 11:47 | RUNE | LONG | atr-trend+ | -0.11 | 0.01 | 0.82 | 0.55 | hard_max_loss | WICK |
| 17138 | 11-27 17:10 | SOL | LONG | jup_yolo_mirrored | -0.17 | 0.14 | 0.72 | 0.53 | atr_sl_hit | WICK |
| 17139 | 11-27 17:47 | MERL | SHORT | atr-trend- | -0.13 | 0.00 | 0.24 | 0.12 | stale_exit | SCRATCH |
| 17140 | 11-27 19:15 | USUAL | LONG | atr-trend+ | +0.04 | 0.68 | 0.17 | 0.26 | profit-monster-trail | SCRATCH |
| 17141 | 11-27 22:12 | POPCAT | LONG | atr-trend+ | +0.05 | 0.60 | 0.41 | 1.15 | profit-monster-trail | SCRATCH |
| 17142 | 11-27 22:32 | BABY | LONG | atr-trend+ | +0.08 | 1.00 | 0.52 | 1.38 | profit-monster-trail | RIDE |
| 17143 | 11-27 23:12 | SOL | LONG | jup_yolo_mirrored | +0.06 | 0.56 | 0.17 | 1.16 | profit-monster-trail | SCRATCH |
| 17144 | 11-27 23:12 | YGG | LONG | atr-trend+ | -0.09 | 0.18 | 1.01 | 1.19 | atr_sl_hit | WICK |
| 17145 | 11-28 00:23 | BIGTIME | LONG | pump-chain+ | +0.27 | 2.99 | 0.04 | 0.21 | hard_tp | SCRATCH |
| 17146 | 11-28 00:50 | LDO | SHORT | atr-trend- | +0.01 | 0.41 | 0.75 | 2.70 | profit-monster-trail | SCRATCH |
| 17147 | 11-28 01:27 | XAI | LONG | atr-trend+ | +0.02 | 0.54 | 0.36 | 0.68 | profit-monster-trail | SCRATCH |
| 17148 | 11-28 01:27 | WLD | SHORT | atr-trend- | +0.04 | 0.48 | 0.45 | 1.16 | profit-monster-trail | SCRATCH |
| 17149 | 11-28 01:50 | BTC | LONG | continuum-trend+ | -0.09 | 0.11 | 0.77 | 3.91 | atr_sl_hit | WICK |
| 17150 | 11-28 01:52 | JUP | LONG | atr-trend+ | -0.10 | 0.01 | 0.76 | 0.63 | hard_max_loss | WICK |
| 17151 | 11-28 02:12 | RESOLV | LONG | atr-trend+ | -0.13 | 0.17 | 1.03 | 1.91 | atr_sl_hit | WICK |
| 17152 | 11-28 11:48 | HYPE | SHORT | jup_yolo_mirrored | +0.04 | 0.36 | 0.63 | 1.93 | profit-monster-trail | SCRATCH |
| 17153 | 11-28 18:47 | PUMP | SHORT | atr-trend- | +0.04 | 0.43 | 0.20 | 0.50 | profit-monster-trail | SCRATCH |
| 17154 | 11-28 18:49 | SOL | SHORT | jup_yolo_mirrored | +0.08 | 0.60 | 0.08 | 3.10 | profit-monster-trail | SCRATCH |
| 17155 | 11-28 22:09 | BTC | SHORT | continuum-osc- | -0.05 | 0.24 | 0.57 | 8.02 | UNIVERSAL_MAX_HOLD | SCRATCH |
| 17156 | 11-28 22:10 | LDO | SHORT | atr-trend- | -0.10 | 0.06 | 0.77 | 0.36 | hard_max_loss | WICK |
| 17157 | 11-28 22:13 | APT | SHORT | atr-trend- | -0.09 | -0.05 | 0.86 | 0.27 | hard_max_loss | WICK |
| 17158 | 11-28 23:13 | GRASS | SHORT | atr-trend- | +0.04 | 0.55 | 0.25 | 1.46 | profit-monster-trail | SCRATCH |
| 17159 | 11-29 00:39 | RUNE | LONG | atr-trend+ | +0.03 | 0.52 | 0.21 | 1.36 | profit-monster-trail | SCRATCH |
| 17160 | 11-29 01:44 | SOL | SHORT | jup_yolo_mirrored | -0.16 | 0.12 | 0.65 | 4.13 | atr_sl_hit | SCRATCH |
| 17161 | 11-29 01:54 | SYRUP | SHORT | atr-trend- | -0.11 | 0.27 | 0.93 | 1.04 | atr_sl_hit | WICK |
| 17162 | 11-29 02:46 | HYPER | SHORT | atr-trend- | +0.02 | 0.39 | 0.75 | 0.81 | profit-monster-trail | SCRATCH |
| 17163 | 11-29 05:57 | PONS | LONG | r2-trend-long3,r2v2-lo | -0.13 | 0.54 | 0.43 | 0.32 | hard_sl | SCRATCH |
| 17164 | 11-29 07:47 | BTC | LONG | jup_yolo_mirrored | -0.15 | -0.00 | 0.40 | 0.59 | atr_sl_hit | SCRATCH |
| 17165 | 11-29 09:08 | TRX | LONG | bb-bounce-v2-long+ | -0.03 | 0.07 | 0.30 | 0.92 | trail_arm_timeout | SCRATCH |
| 17166 | 11-29 11:14 | BABY | LONG | btc-pump-rider+ | +0.02 | 0.30 | 0.06 | 0.17 | profit-monster-trail | SCRATCH |
| 17167 | 11-29 11:54 | XPL | LONG | btc-pump-rider+ | +0.03 | 0.58 | 0.00 | 0.43 | profit-monster-trail | SCRATCH |
| 17168 | 11-29 18:47 | SYRUP | LONG | btc-pump-rider+ | -0.12 | 0.00 | 1.05 | 0.63 | cut-loser-CL-T1 | WICK |
| 17169 | 11-29 18:50 | WLD | LONG | btc-pump-rider+ | -0.09 | -0.04 | 0.83 | 0.56 | hard_max_loss | WICK |
| 17170 | 11-29 22:10 | JUP | LONG | pump-chain+ | +0.01 | 0.56 | 0.38 | 0.77 | trail_arm_timeout | SCRATCH |
| 17171 | 11-29 22:11 | SOL | LONG | jup_yolo_mirrored | +0.14 | 0.91 | 0.65 | 1.43 | profit-monster-trail | RIDE |
| 17172 | 11-29 22:43 | SAGA | LONG | atr-trend+ | +0.05 | 0.59 | 0.74 | 0.85 | profit-monster-trail | SCRATCH |
| 17173 | 11-29 23:22 | COMP | LONG | atr-trend+ | +0.12 | 1.44 | 0.11 | 0.90 | profit-monster-trail | SCRATCH |
| 17174 | 11-30 01:17 | CFX | LONG | btc-pump-rider+ | -0.10 | 0.07 | 0.81 | 0.33 | hard_max_loss | WICK |
| 17175 | 11-30 01:57 | GRASS | LONG | pump-chain+ | +0.05 | 0.92 | 1.00 | 1.04 | trail_arm_timeout | RIDE |
| 17176 | 11-30 02:32 | PENGU | LONG | r2v2-long3 | -0.01 | 0.34 | 0.44 | 0.40 | profit-monster-trail | SCRATCH |
| 17177 | 11-30 02:52 | SOL | LONG | btc-pump-rider+ | +0.05 | 0.36 | 0.15 | 0.46 | profit-monster-trail | SCRATCH |
| 17178 | 11-30 05:59 | BTC | LONG | jup_yolo_mirrored | -0.10 | 0.11 | 0.89 | 1.63 | atr_sl_hit | WICK |
| 17179 | 11-30 10:07 | STABLE | LONG | atr-trend+ | -0.08 | 0.23 | 0.53 | 2.45 | atr_sl_hit | SCRATCH |
| 17180 | 11-30 10:34 | ARB | LONG | btc-pump-rider+ | +0.04 | 0.57 | 0.12 | 0.52 | profit-monster-trail | SCRATCH |
| 17181 | 11-30 11:17 | ARB | LONG | continuation+ | -0.08 | 0.17 | 0.67 | 0.72 | hard_max_loss | WICK |
| 17182 | 11-30 12:27 | BTC | LONG | jup_yolo_mirrored | +0.05 | 0.77 | 0.01 | 0.53 | profit-monster-trail | SCRATCH |
| 17183 | 11-30 18:54 | BTC | LONG | jup_yolo_mirrored | +0.06 | 0.76 | 0.72 | 2.45 | profit-monster-trail | RIDE |
| 17184 | 11-30 19:57 | GRASS | LONG | warrior-sr-confirm+ | +0.04 | 0.59 | 0.86 | 0.89 | profit-monster-trail | SCRATCH |
| 17185 | 11-30 21:09 | BANANA | LONG | pump-chain+ | +0.00 | 0.24 | 0.68 | 0.76 | trail_arm_timeout | WICK |
| 17186 | 11-30 21:12 | SUPER | SHORT | atr-trend- | +0.03 | 0.62 | 0.11 | 0.45 | profit-monster-trail | SCRATCH |
| 17187 | 11-30 21:22 | NEAR | LONG | btc-pump-rider+ | +0.12 | 1.31 | 0.11 | 0.73 | profit-monster-trail | SCRATCH |
| 17188 | 11-30 22:20 | GMX | LONG | bb-squeeze+ | -0.04 | -0.12 | 0.76 | 1.03 | trail_arm_timeout | WICK |
| 17189 | 12-01 02:15 | FOGO | LONG | pump-chain+ | +0.05 | 1.18 | 0.07 | 0.75 | trail_arm_timeout | SCRATCH |
| 17190 | 12-01 02:22 | GRASS | LONG | pump-chain+ | +0.05 | 1.40 | 0.69 | 0.92 | trail_arm_timeout | SCRATCH |
| 17191 | 12-01 02:33 | XAI | LONG | btc-pump-rider+ | +0.02 | 0.56 | 0.19 | 0.40 | profit-monster-trail | SCRATCH |
| 17192 | 12-01 02:57 | BTC | LONG | continuum-trend+,jup_y | +0.03 | 0.44 | 0.03 | 0.30 | profit-monster-trail | SCRATCH |
| 17193 | 12-01 03:27 | W | LONG | atr-trend+ | +0.02 | 0.44 | 0.11 | 0.14 | profit-monster-trail | SCRATCH |
| 17194 | 12-01 03:47 | AVAX | LONG | btc-pump-rider+ | -0.11 | -0.01 | 0.85 | 0.59 | hard_max_loss | WICK |
| 17195 | 12-01 08:37 | GMX | LONG | atr-trend+ | +0.04 | 0.62 | 0.48 | 1.94 | profit-monster-trail | SCRATCH |
| 17196 | 12-01 08:43 | BLUR | LONG | pump-chain+ | +0.02 | 1.69 | 0.03 | 0.95 | trail_sl | SCRATCH |
| 17197 | 12-01 08:57 | BTC | LONG | continuum-trend+ | +0.04 | 0.58 | 0.20 | 0.91 | profit-monster-trail | SCRATCH |
| 17198 | 12-01 09:08 | SYRUP | LONG | btc-pump-rider+ | +0.27 | 3.62 | 0.30 | 0.82 | profit-monster-trail | SCRATCH |
| 17199 | 12-01 09:37 | ENS | LONG | bb-squeeze+ | +0.00 | -0.03 | 0.40 | 1.01 | trail_arm_timeout | SCRATCH |
| 17200 | 12-01 09:47 | POLYX | LONG | atr-trend+ | -0.09 | 0.39 | 0.52 | 4.24 | hard_sl | SCRATCH |
| 17201 | 12-01 09:53 | BTC | LONG | continuum-trend+ | +0.05 | 0.69 | 0.24 | 1.32 | profit-monster-trail | SCRATCH |
| 17202 | 12-01 10:13 | CFX | LONG | atr-trend+ | +0.05 | 0.68 | 0.23 | 2.29 | profit-monster-trail | SCRATCH |
| 17203 | 12-01 10:34 | SOL | LONG | jup_yolo_mirrored | +0.07 | 0.64 | 0.03 | 0.67 | profit-monster-trail | SCRATCH |
| 17204 | 12-01 10:47 | MON | LONG | r2v2-long3 | +0.04 | 0.90 | 0.35 | 0.24 | profit-monster-trail | SCRATCH |
| 17205 | 12-01 11:02 | GOAT | LONG | atr-trend+ | +0.00 | 0.45 | 0.05 | 0.30 | profit-monster-trail | SCRATCH |
| 17206 | 12-01 11:12 | SEI | LONG | atr-trend+ | +0.01 | 0.46 | 0.32 | 1.07 | profit-monster-trail | SCRATCH |
| 17207 | 12-01 12:13 | WLD | LONG | warrior-sr-confirm+ | -0.14 | 0.02 | 1.26 | 1.07 | atr_sl_hit | WICK |
| 17208 | 12-01 13:07 | LTC | LONG | atr-trend+ | -0.09 | 0.01 | 0.56 | 0.25 | hard_max_loss | SCRATCH |
| 17209 | 12-01 13:13 | SAGA | LONG | atr-trend+ | -0.10 | 0.14 | 0.93 | 1.31 | hard_sl | WICK |
| 17210 | 12-01 14:22 | VIRTUAL | LONG | warrior-sr-confirm+ | -0.14 | 0.19 | 0.63 | 0.26 | atr_sl_hit | WICK |
| 17211 | 12-01 14:22 | COMP | LONG | atr-trend+ | +0.02 | 0.50 | 0.53 | 0.66 | profit-monster-trail | SCRATCH |
| 17212 | 12-01 14:49 | RUNE | LONG | btc-pump-rider+ | -0.09 | -0.09 | 0.82 | 0.23 | hard_max_loss | WICK |
| 17213 | 12-02 11:13 | SOL | SHORT | jup_yolo_mirrored | +0.02 | 0.41 | 0.45 | 2.06 | profit-monster-trail | SCRATCH |
| 17214 | 12-02 15:04 | AVNT | SHORT | atr-trend- | +0.07 | 0.90 | 0.04 | 0.34 | profit-monster-trail | SCRATCH |
| 17215 | 12-02 16:08 | ALT | SHORT | atr-trend- | +0.05 | 0.76 | 0.57 | 2.76 | profit-monster-trail | RIDE |
| 17216 | 12-02 17:27 | SOL | SHORT | jup_yolo_mirrored | +0.05 | 0.49 | 0.24 | 1.40 | profit-monster-trail | SCRATCH |
| 17217 | 12-02 19:23 | ZEN | LONG | r2v2-long3 | +0.07 | 0.91 | 0.25 | 1.34 | profit-monster-trail | RIDE |
| 17218 | 12-02 19:37 | LINK | SHORT | atr-trend- | +0.07 | 0.72 | 0.20 | 1.58 | profit-monster-trail | SCRATCH |
| 17219 | 12-02 20:28 | VIRTUAL | LONG | bb-squeeze+ | +0.02 | 0.44 | 0.30 | 0.37 | profit-monster-trail | SCRATCH |
| 17220 | 12-02 20:48 | ICP | LONG | bb-squeeze+ | -0.13 | 0.25 | 0.79 | 0.20 | hard_max_loss | WICK |
| 17221 | 12-02 23:39 | SOL | LONG | jup_yolo_mirrored | +0.07 | 0.68 | 0.28 | 1.54 | profit-monster-trail | SCRATCH |
| 17222 | 12-02 23:44 | CASHCAT | LONG | pump-chain+ | +0.22 | 3.66 | 0.59 | 0.43 | atr_trail_hit | SCRATCH |
| 17223 | 12-02 23:49 | PONS | LONG | r2-trend-long3,r2v2-lo | +0.14 | 2.41 | 0.41 | 0.93 | trail_sl | SCRATCH |
| 17224 | 12-03 01:42 | LINK | SHORT | atr-trend- | +0.05 | 0.62 | 0.10 | 1.00 | profit-monster-trail | SCRATCH |
| 17225 | 12-03 02:10 | ALT | LONG | btc-pump-rider+ | +0.05 | 0.97 | 0.28 | 0.84 | profit-monster-trail | SCRATCH |
| 17226 | 12-03 02:13 | FOGO | LONG | pump-chain+ | -0.02 | 0.51 | 0.64 | 0.37 | atr_trail_hit | WICK |
| 17227 | 12-03 05:42 | BTC | SHORT | ai-trader-auto | +0.94 | 11.17 | 0.46 | 8.11 | manual_trail_hit | RIDE |
| 17228 | 12-03 05:42 | BTC | LONG | ai-trader-auto-hedge | -0.01 | 0.18 | 0.03 | 0.12 | manual_sl_hit | SCRATCH |
| 17229 | 12-03 06:25 | SOL | LONG | jup_yolo_mirrored | +0.02 | 0.41 | 0.03 | 0.25 | profit-monster-trail | SCRATCH |
| 17230 | 12-03 08:52 | FOGO | LONG | pump-chain+ | -0.18 | -0.06 | 1.29 | 0.09 | hard_sl | WICK |
| 17231 | 12-03 12:33 | GMX | SHORT | volume-buildup- | +0.01 | 0.62 | 0.14 | 0.31 | profit-monster-trail | SCRATCH |
| 17232 | 12-03 12:59 | SOL | SHORT | jup_yolo_mirrored | -0.23 | 0.12 | 0.99 | 0.11 | atr_sl_hit | WICK |
| 17233 | 12-03 13:10 | AVNT | SHORT | volume-buildup- | -0.11 | 0.36 | 0.65 | 0.05 | hard_max_loss | WICK |
| 17234 | 12-03 13:52 | BABY | LONG | pump-chain+ | +0.22 | 2.57 | 0.53 | 0.94 | trail_sl | SCRATCH |
| 17235 | 12-03 14:09 | BANANA | LONG | pump-chain+ | +0.04 | 1.39 | 0.34 | 0.63 | atr_trail_hit | SCRATCH |
| 17236 | 12-03 14:14 | FOGO | LONG | pump-chain+ | +0.01 | 1.37 | 0.07 | 0.55 | atr_trail_hit | SCRATCH |
| 17237 | 12-03 14:50 | BTC | SHORT | ai-trader-auto | -0.40 | 0.19 | 3.55 | 0.88 | manual_sl_hit | WICK |
| 17238 | 12-03 14:50 | BTC | LONG | ai-trader-auto-hedge | +0.05 | 1.13 | 0.19 | 0.17 | manual_trail_hit | SCRATCH |
| 17239 | 12-03 14:59 | LDO | SHORT | volume-buildup- | +0.02 | 0.76 | 0.20 | 0.09 | profit-monster-trail | SCRATCH |
| 17240 | 12-03 15:03 | SEI | SHORT | volume-buildup- | -0.13 | 0.05 | 0.34 | 0.25 | hard_max_loss | SCRATCH |
| 17241 | 12-03 15:29 | BANANA | LONG | pump-chain+ | -0.03 | 0.50 | 0.47 | 0.77 | trail_arm_timeout | SCRATCH |
| 17242 | 12-03 15:37 | FOGO | LONG | pump-chain+ | -0.16 | 0.77 | 1.02 | 0.17 | atr_sl_hit | WICK |
| 17243 | 12-03 19:01 | HYPE | SHORT | jup_yolo_mirrored | +0.10 | 0.51 | 0.57 | 0.36 | profit-monster-trail | SCRATCH |
| 17244 | 12-03 20:20 | XPL | LONG | btc-pump-rider+ | +0.01 | 0.60 | 0.67 | 0.56 | profit-monster-trail | SCRATCH |
| 17245 | 12-03 20:27 | HYPER | LONG | btc-pump-rider+ | +0.06 | 0.76 | 0.20 | 0.46 | profit-monster-trail | SCRATCH |
| 17246 | 12-03 20:29 | INJ | LONG | btc-pump-rider+ | +0.11 | 0.81 | 0.39 | 0.51 | profit-monster-trail | SCRATCH |
| 17247 | 12-03 21:15 | FOGO | LONG | pump-chain+ | +0.20 | 3.07 | 0.07 | 0.36 | atr_trail_hit | SCRATCH |
| 17248 | 12-03 21:31 | XPL | LONG | btc-pump-rider+,contin | -0.02 | 0.50 | 0.43 | 0.28 | profit-monster-trail | SCRATCH |
| 17249 | 12-03 21:39 | DYDX | LONG | btc-pump-rider+ | +0.04 | 0.43 | 0.06 | 0.14 | profit-monster-trail | SCRATCH |
| 17250 | 12-03 21:48 | AIXBT | LONG | btc-pump-rider+ | +0.02 | 0.44 | 0.63 | 0.67 | profit-monster-trail | SCRATCH |
| 17251 | 12-04 00:33 | AVAX | LONG | pump-chain+ | +0.00 | 0.67 | 0.32 | 0.76 | trail_arm_timeout | SCRATCH |
| 17252 | 12-04 01:03 | ETH | LONG | jup_yolo_mirrored | +0.03 | 0.64 | 0.00 | 0.16 | profit-monster-trail | SCRATCH |
| 17253 | 12-04 03:14 | HBAR | LONG | btc-pump-rider+ | +0.05 | 0.78 | 0.09 | 0.44 | profit-monster-trail | SCRATCH |
| 17254 | 12-04 03:17 | FARTCOIN | LONG | btc-pump-rider+ | +0.11 | 1.23 | 0.05 | 0.32 | profit-monster-trail | SCRATCH |
| 17255 | 12-04 03:17 | JUP | LONG | btc-pump-rider+ | +0.03 | 0.40 | 0.37 | 0.27 | profit-monster-trail | SCRATCH |
| 17256 | 12-04 06:39 | CASHCAT | LONG | pump-chain+ | -0.04 | 0.96 | 0.64 | 0.18 | atr_sl_hit | FADE-BACK |
| 17257 | 12-04 06:43 | INJ | LONG | pump-chain+ | -0.09 | 0.23 | 0.63 | 0.12 | hard_max_loss | WICK |
| 17258 | 12-04 06:45 | CELO | SHORT | atr-trend- | +0.02 | 0.44 | 0.17 | 0.24 | profit-monster-trail | SCRATCH |
| 17259 | 12-04 07:02 | BTC | SHORT | ai-trader-auto | -0.08 | 2.07 | 0.80 | 3.41 | manual_sl_hit | FADE-BACK |
| 17260 | 12-04 07:02 | BTC | LONG | ai-trader-auto-hedge | -0.01 | 0.44 | 0.06 | 0.04 | manual_sl_hit | SCRATCH |
| 17261 | 12-04 07:13 | ETH | SHORT | jup_yolo_mirrored,volu | +0.07 | 0.83 | 0.80 | 0.71 | profit-monster-trail | SCRATCH |
| 17262 | 12-04 07:29 | GOAT | LONG | pump-chain+ | -0.13 | 0.02 | 1.18 | 0.39 | atr_sl_hit | WICK |
| 17263 | 12-04 08:39 | ALGO | LONG | pump-chain+ | -0.16 | 0.24 | 0.49 | 0.13 | hard_max_loss | SCRATCH |
| 17264 | 12-04 08:46 | GRASS | LONG | pump-chain+ | -0.05 | 0.67 | 0.63 | 0.77 | trail_arm_timeout | SCRATCH |
| 17265 | 12-04 09:01 | GOAT | LONG | pump-chain+ | -0.09 | 0.16 | 0.64 | 0.78 | trail_arm_timeout | WICK |
| 17266 | 12-04 10:18 | TURBO | SHORT | atr-trend- | -0.15 | -0.19 | 1.31 | 0.13 | cut-loser-CL-T1 | WICK |
| 17267 | 12-04 13:17 | ETH | LONG | jup-liq+ | +0.04 | 0.68 | 0.36 | 0.26 | profit-monster-trail | SCRATCH |
| 17268 | 12-04 13:18 | BTC | LONG | jup_yolo_mirrored | +0.05 | 0.97 | 0.17 | 0.25 | profit-monster-trail | SCRATCH |
| 17269 | 12-04 13:22 | BANANA | LONG | atr-trend+ | +0.05 | 0.70 | 0.26 | 0.17 | profit-monster-trail | SCRATCH |
| 17270 | 12-04 13:47 | PUMP | LONG | btc-pump-rider+ | -0.11 | 0.04 | 0.49 | 0.22 | hard_max_loss | SCRATCH |
| 17271 | 12-04 13:48 | JUP | LONG | pump-chain+ | +0.03 | 0.53 | 0.53 | 0.77 | trail_arm_timeout | SCRATCH |

RIDE: n=16 net=$+2.20
WICK: n=47 net=$-5.75
FADE-BACK: n=2 net=$-0.12
SCRATCH: n=129 net=$+3.91
TOTAL n=194 net=$+0.24
