# Turtle Breakout Strategy — Spec

**Date:** 2026-12-21 (rev. 2 — incorporates independent audit: [brain/verdicts/2026-12-21T2200Z-turtle-spec-verdict.md](verdicts/2026-12-21T2200Z-turtle-spec-verdict.md))
**Source of truth:** TradingView "Turtle Breakout - Revelio" (Pine v6, full source below), by RevelioYT.
**Goal:** Build a strategy with this indicator at its core, inside Hermes.

---

## TLDR

The Pine script is a faithful Turtle/Donchian system: 20-day-high breakout entry, fixed 2×ATR(20) stop, 10-day-low exit, daily session bars that roll over at 17:00 New York, plus a day-trading schedule (flat 16:30, re-enter 18:00, blocked Fri ≥16:30 / Sat / Sun before 18:00). We already have ~85% of the infrastructure — including **9 years of 1h BTC/ETH history sitting in `data/klines_multiyear.db`** (audited 2026-12-21). What's missing: (1) a session-bar aggregator + a ~69-day top-up, (2) a pure `turtle_core` state machine, (3) a backtest, (4) a signal module + constants, and (5) a Turtle-owned exit path so `tpsl_utils` canonical trailing doesn't fight the Turtle stop. Build order below.

---

## 1. Theory (from the source)

Classic Turtle Trading Rule (Donchian channel breakout), long-only, adapted to 24/7 crypto markets with New-York-day session dating.

### Rules

| Parameter | Default | Meaning |
|---|---|---|
| N | 20 | Entry: break above the **highest high of the last N completed session-days** |
| M | 10 | Exit: **lowest low of the last M completed session-days** |
| ATR length | 20 (days) | Wilder smoothing of daily True Range |
| ATR multiple | 2.0 | Stop = **2 ATR below entry**, fixed for the whole trade |
| Session rollover | 17:00 America/New_York | A "trading day" runs 17:00 → 17:00 NY; only **completed** days update bands/ATR |
| Day-trading mode (default on) | close 16:30 NY, re-enter 18:00 NY | Flat into the rollover; re-enter if the setup is still valid; blocked Fri ≥16:30, all Saturday, Sun <18:00 — **Sunday from 18:00 NY is tradable** |

### Exact semantics (what the Pine code does — the spec is the code)

1. **Session bars.** A new session starts at each 17:00 NY rollover (calendar arithmetic keeps the local clock fixed through DST). Every session — including weekend sessions (crypto trades 24/7) — updates the bands once complete. The first loaded day is discarded (usually partial), **and its `prevClose` is never seeded**: the first *retained* day's TR = `H−L` only (no prevClose term).
2. **ATR.** Daily TR = `max(H−L, |H−prevC|, |L−prevC|)`. Seed = mean of the first 20 TRs, then Wilder: `atr = (atr*19 + tr)/20`.
3. **Entry.** `entryLevel = max(highs of last N sessions)` (only when N sessions are loaded). Breakout = intrabar `high > entryLevel` while flat. Fill reference = `max(entryLevel, open)` (a gap fills at the open). **Stop = `max(entryLevel, open) − 2.0 × ATR`, fixed for the trade.**
4. **Exit.** While long, exit when `low < max(stop, exitLevel)` where `exitLevel = min(lows of last M sessions)`. The `max(stop, exitLevel)` can **loosen** when the 10-day low falls — but never below the fixed 2×ATR stop. Exit fill = `min(open, max(stop, exitLevel))` — a gap-down fills at the **open**. On the breakout bar itself, a `low < stop` stops the trade out in the same bar.
5. **Warmup gate.** No events at all until `entryLevel` **and** `exitLevel` **and** `atr` are all non-na — i.e. ≥ max(N, M, atrLen) retained sessions (20 with defaults; matters for the N=10 sweep point).
6. **Day-trading schedule.** `allowed` = not Sat; not Sun before 18:00; not Fri at/after 16:30; and (clock < 16:30 or ≥ 18:00). **Sunday from 18:00 NY onward is fully tradable** (the weekend gap is Fri 16:30 → Mon 00:00 only in the sense that Sat is out and Sun is out until 18:00 — do not hardcode "flat until Monday"). At/after the 16:30 deadline the position closes (at the next open if the candle is missed). Re-entry from 18:00: if still valid (`open ≥ max(stop, exitLevel)`) the trade re-enters at the open. Deadline rolls past weekends to the next weekday 16:30.
7. **Confirmation.** All state updates happen on **closed bars** (`barstate.isconfirmed`); alerts fire "confirmed at candle close". No repainting.
8. **Disallowed-window breakouts.** A breakout that occurs while `allowed` is false still sets `signalLong` + `stop` (marks the signal) but does **not** enter; it enters later via the re-entry path once allowed. A breakout bar that immediately stops out still emits an `entryEvent` (matters for trade counting).
9. **Events emitted:** `entry`, `re-entry`, `scheduled close`, `signal exit` — these become our signal/exit triggers.

### Design notes / implications

- This is a **slow** system: entries happen at most once per session-day per symbol, positions can run for days (position mode) or be cut daily (day-trade mode).
- It is **long-only** in the source. The short twin (break of the 20-day low, stop above, exit = 10-day high) is the standard Turtle variant and maps directly onto Hermes' "every dump is a short" philosophy — v2 candidate.
- Expectancy profile: low hit rate, high payoff (classic breakout). Fits the house metric (net-of-cost expectancy per trade, hit rate = diagnostic).

---

## 2. What we already have (verified)

| Piece | Where | Status |
|---|---|---|
| Candle store (1m/5m/15m/1h/4h, OHLCV) | `/root/.hermes/data/candles.db` | ✅ live, but 15m+ only since **2026-09-22 (~90 days)**; 1m only 30 days. No daily/session table |
| **Deep 1h history (already exists!)** | `/root/.hermes/data/klines_multiyear.db` (`klines_1h_multiyear`) | ✅ **BTC/ETH 2017-08-17 → 2026-10-13 (9y), SOL 6y, DOGE 7y, 278k rows** — needs ~69-day top-up + copy into session bars |
| Paginated deep fetcher (mostly exists) | `scripts/fetch_binance_candles.py` (`--start-date` + 1000-candle chunks) | ⚠️ `MS_PER_CANDLE`/`TARGET_CANDLES` maps only cover 1m/5m — **one-line interval-map fix** for `1h` |
| Candle fetchers (Binance klines + Hyperliquid candleSnapshot) | `scripts/price_collector.py` (`_fetch_binance_candles`, `_fetch_hl_candles`), `scripts/fetch_binance_candles.py` | ✅ interval maps lack `1d`, but Binance 1h/1d pagination is trivial |
| Local aggregation pattern | `scripts/backfill_candles_5m.py` | ✅ reuse pattern for session bars |
| Signal framework | `scripts/signals/__init__.py` (`SIGNAL_REGISTRY`, `register_signal`, fast/slow), `scripts/signals_runner.py` (runs every minute via pipeline) | ✅ drop-in for a new signal file |
| Enable flags / constants | `scripts/hermes_constants.py` | ✅ all Turtle params go here (house rule: no hardcoded constants) |
| Confluence / signal compactor | `scripts/signal_compactor.py`, `STANDALONE_BYPASS_SIGNALS` | ✅ Turtle is a solo strategy → needs the solo-bypass path |
| Backtest harnesses | 14 × `scripts/backtest_*.py` (+ `wave_backtest.py`), skill `skills/shared/signal-backtest`, results in `data/*.json` (20 backtest JSONs) | ✅ copy the pattern; **cost model lives in `backtest_retest_fade.py` (`FEE_RT=0.0009, SLIP_RT=0.0010`) — `backtest_composite.py` has no cost model** |
| Exit-authority pattern (strategy owns its exits) | `scripts/manual_exit_manager.py` (CEO trades), `ride_it_exit.py`, delegation hooks in `position_manager.py` (`_match_exit_config`) | ✅ exact pattern to copy for Turtle exits |
| ATR SL/TP authority | `scripts/tpsl_utils.py` | ⚠️ **conflict** — canonical trailing (1.2% trail, ATR floor) would fight the Turtle stop. Must be excluded for Turtle trades |
| Execution | `position_manager.py`, `auto_trader.py`, `manual-trade-override` skill (explicit SL/TP mandatory at open), kill switches (`LIVE_TRADING_ENABLED` + `hype_live_trading.json`) | ✅ |
| Trade store / analytics | PostgreSQL `brain` (**7,101 trades** verified, 109 cols incl. `signal_metadata`, MFE/MAE) | ✅ Turtle trades land here with `signal='turtle-breakout'` |
| Regime scanners, blacklists, dashboards | `15m/4h_regime_scanner.py`, `hermes_constants.py`, nginx dashboards | ✅ |
| Rollout + verification skills | `automatic-implementation` (shadow→enforce), `own-conclusions` (independent audit → `brain/verdicts/`), `bug-hunter` | ✅ mandated by AGENTS.md |
| Entry session gate (already exists) | `scripts/entry_gates.py:317` `session_timing_gate()` — blocks **Sunday 00:00–06:00 UTC**, `ENTRY_SESSION_FILTER_ENABLED=True` | ⚠️ live gate that will also hit Turtle signals — decide scope (it is UTC-Sunday, not NY — different window from the Pine `allowed`) |
| NY-time / session-bar machinery | **does not exist** — no `America/New_York`/`zoneinfo`/`pytz` in `scripts/`, no session aggregator, no 1d/session table anywhere (auto_trader.py's "17:00" is a comment timestamp) | ❌ build it (the `session_timing_gate` above is day-of-week only, not NY session dating) |

### The data gap (smaller than it first looked)

Live `candles.db` depth = **~90 days**. With weekend sessions counted (the strategy counts them), that's ~88–90 sessions; minus a ~20-session warmup (max(N, M, atrLen)) → ~68 testable sessions. Thin for a *time-based* out-of-sample split, but **the deep history already exists**: `data/klines_multiyear.db` has 9 years of 1h BTC/ETH (SOL 6y, DOGE 7y) through 2026-10-13. Build plan: top up the ~69-day gap (the paginated fetcher in `fetch_binance_candles.py` works after a one-line interval-map fix), then aggregate 1h → session bars in one pass. Everything reads local after that (house rule).

---

## 3. What we need to build

Build order — each step is independently testable:

### Step 1 — Session-bar store + backfill (`scripts/backfill_turtle_sessions.py`)
- New table `session_bars(token, session_start_ts, open, high, low, close, volume)` in `candles.db` — session = 17:00 NY → 17:00 NY, DST-correct (`zoneinfo`), weekend sessions kept (mirrors Pine), first partial session discarded.
- Source: **`data/klines_multiyear.db` already has 9y of 1h BTC/ETH (SOL/DOGE too) through 2026-10-13** — copy/aggregate that, then top up the ~69-day gap to now using `fetch_binance_candles.py` after fixing its interval maps (`MS_PER_CANDLE`/`TARGET_CANDLES` only cover 1m/5m — one-line fix each). Aggregate 1h → session bars in one pass.
- Universe: majors first (BTC, ETH + top liquid).
- Live maintenance: aggregate the current session from `candles_1h` every pipeline run (cheap), finalize on rollover.
- `candles_lock.py` respected for writes.

### Step 2 — Pure engine (`scripts/turtle_core.py`)
- No I/O. `state = TurtleState(N, M, atr_len, atr_mult)`; `state.on_session_bar(o,h,l,c)` → updates bands/ATR; `state.on_intraday_bar(ts, o, h, l, c)` → returns events: `ENTRY, REENTRY, SCHED_CLOSE, SIGNAL_EXIT` with levels (`entry_level`, `exit_level`, `stop`, `deadline`).
- Port the Pine logic **line-for-line** (semantics in §1) — this file is the single source of truth for both backtest and live signal.
- Self-check: `python3 turtle_core.py` runs an assert-based demo replaying a synthetic series (house rule: one runnable check).

### Step 3 — Backtest (`scripts/backtest_turtle.py`)
- Walk `session_bars` for bands; execute intraday events on 1m/15m candles (entry fill = `max(entryLevel, open)`; same-bar stop check on breakout bar; schedule closes at 16:30/18:00 NY).
- Costs: reuse the cost model in `backtest_retest_fade.py` (`FEE_RT=0.0009, SLIP_RT=0.0010`) — `backtest_composite.py` has **no** cost model, don't copy it.
- Output: **net-of-cost expectancy per trade** (primary, per house goal metric), n, hit rate, payoff, max drawdown, MFE/MAE, per-year/OOS split. JSON to `brain/` + console table.
- Parameter sensitivity sweep (N∈{10,20,55}, M∈{5,10,20}, ATRmult∈{1.5,2,3}) — report, don't cherry-pick.
- **Mandated:** independent re-run by a separate agent (`own-conclusions`) before anything ships.

### Step 4 — Signal module (`scripts/signals/turtle_breakout.py`)
- Reads `turtle_core` state + live session bars; emits `entry` / `re-entry` events as Hermes signals (`source='turtle-breakout'`), writes outcome tracking for backfill.
- Registered in `SIGNAL_REGISTRY` (slow set — it's session-paced), flag `TURTLE_BREAKOUT_ENABLED = False` in `hermes_constants.py`.
- Shipped OFF → shadow collection via `automatic-implementation` skill → flip ON with T's approval.

### Step 5 — Turtle-owned exits (`scripts/turtle_exit_manager.py`)
- Copy the `manual_exit_manager` pattern: for trades with `signal='turtle-breakout'`, `position_manager` delegates SL/exit to the Turtle manager — **fixed 2×ATR stop, 10-day-low exit, schedule close** — and `tpsl_utils.compute_atr_sl_tp` is skipped (its canonical 1.2% trail would liquidate a valid Turtle trade on bar 1).
- Mandatory `--sl`/`--target` at open (house rule) = Turtle stop and first exit level.
- Schedule enforcement (16:30 close / 18:00 re-enter / weekend window Fri 16:30 → Sun 18:00) rides the existing minute-level pipeline step. Note: the live `entry_gates.session_timing_gate()` (Sunday 00:00–06:00 UTC block) also applies to Turtle signals — decide explicitly whether Turtle is exempt.

### Step 6 — Rollout
1. Backtest + independent audit (own-conclusions) → verdict to `brain/verdicts/`.
2. Shadow: signals recorded, no trades (automatic-implementation staggered rollout).
3. Paper/small live with explicit levels via manual-trade-override path.
4. Enforce ON only after T approves based on shadow expectancy.

**Total new code: ~4 files + 1 table + constants. Everything else is reuse.**

---

## 4. Open decisions for T

| # | Decision | Recommendation |
|---|---|---|
| 1 | Day-trading mode (flat 16:30 NY) vs position mode (hold until 10-day-low) | Test **both** in Step 3; day-trade mode matches how Hermes already manages intraday risk, position mode is the "real" Turtle |
| 2 | Universe | Majors first (BTC/ETH) — hotset is memecoin-heavy and 90 days deep; Turtle needs depth and liquidity |
| 3 | Short twin (20-day-low breakdown short) | v2 — directly serves "every dump is a short"; don't block v1 on it |
| 4 | Risk sizing | Reuse existing sizing ($11.10 floor etc.); Turtle gives the stop distance, sizing stays house-standard |
| 5 | Shadow duration | ≥30 days or ≥30 signals, whichever is longer |

---

## 5. Pine source (v6, as provided — archived here for reference)

```pine
//@version=6
indicator("Turtle Breakout - Revelio", shorttitle="Turtle Breakout", overlay=true, max_lines_count=100)

// Long-only breakout system, as tested in the video.
// Trading days run from 17:00 to 17:00 New York. Bands and ATR use completed days only.
// Entry: the price goes above the highest high of the last 20 days.
// Stop loss: 2 ATR below the entry price, fixed for the whole trade (standard 20-day ATR, Wilder's smoothing).
// Trailing exit: the lowest low of the last 10 days. The trade exits at whichever of the two is higher.
// Day-trading mode: close at 16:30 New York, re-enter from 18:00 if the trade is still valid, flat over the weekend.
// This is an indicator: it draws and alerts, it does not place orders.
// Blue shading = position held.

const string TZ = "America/New_York"
const int ROLLOVER_M = 17 * 60
int N = input.int(20, "Entry: highest high of the last N days", minval=2, maxval=400, group="Rules")
int M = input.int(10, "Exit: lowest low of the last M days", minval=2, maxval=400, group="Rules")
int atrLen = input.int(20, "ATR length (days)", minval=2, maxval=400, group="Rules")
float atrMult = input.float(2.0, "Stop loss (ATR multiple below entry)", minval=0.5, step=0.5, group="Rules")
bool dayTrading = input.bool(true, "Day-trading mode: close before the rollover, re-enter after", group="Schedule")
int closeH = input.int(16, "Close at (New York time)", minval=0, maxval=23, inline="close", group="Schedule")
int closeMin = input.int(30, ":", minval=0, maxval=55, step=5, inline="close", group="Schedule")
int openH = input.int(18, "Re-enter from (New York time)", minval=0, maxval=23, inline="open", group="Schedule")
int openMin = input.int(0, ":", minval=0, maxval=55, step=5, inline="open", group="Schedule")
bool showBg = input.bool(true, "Shade candles while in position", group="Display")

int CLOSE_M = closeH * 60 + closeMin
int OPEN_M = openH * 60 + openMin
if barstate.isfirst
    if not chart.is_standard or not timeframe.isminutes or timeframe.multiplier > 30 or 30 % timeframe.multiplier != 0
        runtime.error("Use regular candles on a 1, 5, 15 or 30-minute chart.")
    if dayTrading and CLOSE_M >= OPEN_M
        runtime.error("The close time must be earlier than the re-entry time.")
    if dayTrading and (CLOSE_M % timeframe.multiplier != 0 or OPEN_M % timeframe.multiplier != 0)
        runtime.error("Close and re-entry times must fall on a candle boundary of this chart (for example 16:30 and 18:00 on a 30-minute chart).")

// Calendar arithmetic keeps local clock times fixed through daylight saving and month/year changes.
nyTime(int t, int dayOffset, int h, int m) =>
    timestamp(TZ, year(t, TZ), month(t, TZ), dayofmonth(t, TZ) + dayOffset, h, m)

deadlineFor(int t) =>
    int mins = hour(t, TZ) * 60 + minute(t, TZ)
    int d = nyTime(t, mins >= CLOSE_M ? 1 : 0, 0, 0)
    while dayofweek(d, TZ) == dayofweek.saturday or dayofweek(d, TZ) == dayofweek.sunday
        d := nyTime(d, 1, 0, 0)
    nyTime(d, 0, closeH, closeMin)

remember(array<float> values, float value, int length) =>
    array.push(values, value)
    if array.size(values) > length
        array.shift(values)

int nyMin = hour(time, TZ) * 60 + minute(time, TZ)
int nyDow = dayofweek(time, TZ)
int sessionStart = nyTime(time, nyMin < ROLLOVER_M ? -1 : 0, int(ROLLOVER_M / 60), ROLLOVER_M % 60)
bool newSession = na(sessionStart[1]) or sessionStart != sessionStart[1]
var array<float> highs = array.new_float()
var array<float> lows = array.new_float()
var float atr = na
var float atrSeed = 0.0
var int atrCount = 0
var float dHigh = na
var float dLow = na
var float dClose = na
var float prevClose = na
var bool skipFirst = true

// Discard the first loaded day (usually incomplete). Only completed days update the bands and the ATR.
if barstate.isconfirmed
    if newSession
        if not na(dHigh)
            if skipFirst
                skipFirst := false
            else
                remember(highs, dHigh, N)
                remember(lows, dLow, M)
                float tr = na(prevClose) ? dHigh - dLow : math.max(dHigh - dLow, math.max(math.abs(dHigh - prevClose), math.abs(dLow - prevClose)))
                if na(atr)
                    atrSeed += tr
                    atrCount += 1
                    if atrCount == atrLen
                        atr := atrSeed / atrLen
                else
                    atr := (atr * (atrLen - 1) + tr) / atrLen
                prevClose := dClose
        dHigh := high
        dLow := low
        dClose := close
    else
        dHigh := math.max(dHigh, high)
        dLow := math.min(dLow, low)
        dClose := close

float entryLevel = array.size(highs) == N ? array.max(highs) : na
float exitLevel = array.size(lows) == M ? array.min(lows) : na
bool allowed = not dayTrading or ((nyMin < CLOSE_M or nyMin >= OPEN_M) and nyDow != dayofweek.saturday and not (nyDow == dayofweek.sunday and nyMin < OPEN_M) and not (nyDow == dayofweek.friday and nyMin >= CLOSE_M))

var bool signalLong = false
var bool held = false
var float stop = na
var int deadline = na
var bool signalMarked = false
var int signalStart = na
var float signalPrice = na
var int lastHeldTime = na
var float lastHeldPrice = na
bool entryEvent = false
bool reentryEvent = false
bool closeEvent = false
bool exitEvent = false
bool shadeHeld = held and (not dayTrading or time < deadline)
float entryMark = na
float exitMark = na
bool exitWhileFlat = false

if barstate.isconfirmed and not na(entryLevel) and not na(exitLevel) and not na(atr)
    bool wasLong = signalLong
    bool breakout = not wasLong and high > entryLevel
    float signalExit = na
    if breakout
        signalMarked := false
        stop := math.max(entryLevel, open) - atrMult * atr
        signalLong := true
        exitEvent := low < stop
    else if wasLong
        exitEvent := low < math.max(stop, exitLevel)
    if exitEvent
        signalExit := wasLong ? math.min(open, math.max(stop, exitLevel)) : stop
        signalLong := false

    // Handling missing candles for daily break or weekend.
    if dayTrading and held and time >= deadline
        lastHeldTime := time
        lastHeldPrice := open
        held := false
        closeEvent := true
    if not held and allowed
        entryEvent := breakout
        reentryEvent := wasLong and open >= math.max(stop, exitLevel)
        if entryEvent or reentryEvent
            if not signalMarked
                entryMark := breakout ? math.max(entryLevel, open) : open
                signalStart := time
                signalPrice := entryMark
                signalMarked := true
            held := true
            deadline := deadlineFor(time)

    // Include the closing candle in the shading.
    shadeHeld := held

    // Re-entry uses the open, so a stop hit later in the same candle still closes the position.
    if held
        lastHeldTime := time
        lastHeldPrice := exitEvent ? signalExit : close
        if exitEvent
            held := false
        else if dayTrading and time_close == deadline
            held := false
            closeEvent := true

    // Dashed line to highlight the whole trade.
    if exitEvent and signalMarked
        exitWhileFlat := not shadeHeld
        exitMark := exitWhileFlat ? math.max(stop, exitLevel) : signalExit
        line.new(signalStart, signalPrice, lastHeldTime, lastHeldPrice, xloc=xloc.bar_time, color=lastHeldPrice >= signalPrice ? color.lime : color.red, style=line.style_dashed)
        signalMarked := false

float activeStop = signalLong ? math.max(stop, exitLevel) : na
plot(entryLevel, "Entry band", color=color.teal, linewidth=2, style=plot.style_stepline)
plot(exitLevel, "Exit band", color=color.orange, style=plot.style_stepline, trackprice=true)
plot(activeStop, "Active exit (higher stop)", color=color.red, linewidth=2, style=plot.style_linebr)
bgcolor(showBg and shadeHeld ? color.new(#2962FF, 80) : na, title="Position held")
plotshape(entryMark, title="Entry", style=shape.triangleup, location=location.absolute, color=color.lime, size=size.small, display=display.pane)
plotshape(exitMark, title="Exit", style=shape.xcross, location=location.absolute, color=exitWhileFlat ? color.gray : color.red, size=size.small, display=display.pane)

// Exit ends the trade signal.
// Re-entry for dayTrading mode also covers the first entry after a breakout that happened during the break.
alertcondition(entryEvent, "Entry", "Turtle: entry signal on {{ticker}}; confirmed at candle close.")
alertcondition(reentryEvent, "Re-entry", "Turtle: re-entry signal on {{ticker}}; confirmed at candle close.")
alertcondition(closeEvent, "Scheduled close", "Turtle: scheduled close on {{ticker}} (or first quote after a missed close); confirmed at candle close.")
alertcondition(exitEvent, "Signal exit", "Turtle: trade signal ended on {{ticker}} (you may already be flat by schedule); confirmed at candle close.")
```
