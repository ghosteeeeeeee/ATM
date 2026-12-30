# stoch-extreme — Signal Spec (2026-12-30)

**Status:** BUILT, registered, **flags OFF** pending backtest review + CEO approval.
**Author:** signal-lab + add-signal skills (lead agent).
**Requested by:** CEO — "long when stochastic 300,30 goes below 15, short when it goes over 90".

---

## 1. Thesis (signal-lab Step 1)

**Market mechanic: mean reversion from oscillator extremes.**

Stochastic %K(300) measures where close sits inside the 300-bar high/low range.
A reading < 15 means price is pinned at the bottom of a 3.1-day range (on 15m:
300 × 15m = 75h) — the move into that corner is an overshoot: stop cascades,
liquidations, and panic selling push price below value. Once selling pressure
exhausts, price reverts toward the range mean. The mirror applies at > 90
(%) — blow-off top, buyers exhausted, price reverts down.

Why 300/30 and not the default 14/3:
- Length 300 = slow regime oscillator, not noise. It only registers *sustained*
  one-sided moves, so < 15 is a genuinely extended condition, not a15-minute wobble.
- %D smoothing 30 filters the signal line; we trade %K (smoothed=1, i.e. raw),
  matching what the CEO sees on the chart.

**Failure mode to respect:** in a strong trend, K can pin < 15 (or > 90) for a
long time — fading a trend = catching a falling knife. Mitigations: dwell
requirement (backtest-tuned), per-episode single fire, hard ATR stop, and the
existing Layer-2 trend filter is **exempted** for this signal (mean reversion
must fire into trends — same rationale as `inverse_accel_300` /
`oversold_bounce`), while regime/blacklist/cooldown/compactor gates all still
apply.

## 2. Entry conditions (signal-lab Step 2)

All conditions testable, 2 conditions + confirmation (per skill: ≤3):

```
ENTRY LONG : %K(300, sm1) < 15 on candles_{TF}, continuously for DWELL bars (fires at bar == DWELL of the episode)
ENTRY SHORT: %K(300, sm1) > 90 on candles_{TF}, continuously for DWELL bars (fires at bar == DWELL of the episode)
```

- **One fire per episode**: an episode = maximal run of consecutive closed bars
  with %K on the wrong side of the threshold. Re-entry blocked while a position
  is open (backtest) / per-token+direction cooldown (live).
- **%K definition** (standard stochastic, matches TradingView `Stoch` with
  K smoothing 1):
  `%K = 100 × (close − LL(K_length)) / (HH(K_length) − LL(K_length))`,
  LL/HH = lowest low / highest high over the last `K_length` bars.
  %D = SMA(%K, D_smooth) — chart parity only; **not computed live** (entry is
  %K-only, so no D_SMOOTH constant exists in hermes_constants.py).
- **Primary timeframe: 15m** (CEO observes the setup on 15m). Backtested on
  1m / 15m / 1h to confirm robustness before any TF change.
- **Depth confirmation**: confidence scales with how deep %K is past the
  threshold (deeper = more extended = higher confidence), floored/capped by
  constants.
- **Guards (Layer 1)**: price staleness (15m → `STOCH_EXTREME_STALENESS_SEC`
  = 2700s — skill default 1800s is one exact TF period and too tight for
  collector cadence; 45 min gives lag headroom while still freezing a dead
  collector), per-token+direction
  cooldown, LONG/SHORT blacklists, master + per-direction kill switches.

## 3. Exit rules (signal-lab Step 3)

The backtest runs **all three live exit systems** as separate variants (per
CEO request: pm / trail / atr):

| Variant | Stop | Profit-taking | Source of truth |
|---------|------|---------------|-----------------|
| **pm** (profit-monster) | ATR SL: `clamp(k×ATR14, ATR_SL_MIN 1.5%, ATR_SL_MAX 2.5%)` | T1 close at +0.65%…2.0%, T2 close at +2.0%…5.0%; PM trail arms at +0.40%, tiered giveback 0.20/0.50/0.80/1.20% by peak | `profit_monster.py`, `hermes_constants.py` PM_* / ATR_SL_* |
| **trail** (brain/HL trailing) | Hard SL 1.5% (`STOP_LOSS_DEFAULT`) | Trailing stop arms at +0.40% (`TRAILING_ACTIVATION_PCT`), giveback 1.20% (`TRAILING_DISTANCE_PCT`), no TP | `hermes_constants.py` trailing block |
| **atr** (ATR SL/TP) | `clamp(k×ATR14, 1.5%, 2.5%)`, trails with peak (tighten-only) | TP = `clamp(2.0×SL, ATR_TP_MIN 1.5%, ATR_TP_MAX 2.0%)` | `tpsl_utils.compute_atr_sl_tp` defaults |

All variants share:
- **Max-hold time exit** (thesis invalidation): 24h — force close at bar close.
- **Fees**: 0.045%/side HL taker (0.09% round trip) netted from every trade.
- **Intrabar resolution**: SL checked against low (LONG) / high (SHORT), TP
  against the opposite; if both touch in one bar, SL assumed first (conservative).
  Trail/PM-tier decisions use bar close (PM fires on ~1-min wakes live; close is
  the closest bar-granular approximation).

## 4. Parameters (all in `hermes_constants.py`, no magic numbers in script)

```
STOCH_EXTREME_ENABLED = False            # master kill-switch (OFF at ship)
STOCH_EXTREME_PLUS_ENABLED = False       # LONG
STOCH_EXTREME_MINUS_ENABLED = False      # SHORT
STOCH_EXTREME_K_LENGTH = 300             # %K lookback (chart: 300)
STOCH_EXTREME_K_SMOOTH = 1               # %K smoothing (chart: 1)
STOCH_EXTREME_LONG_THRESHOLD = 15.0      # fire LONG below
STOCH_EXTREME_SHORT_THRESHOLD = 90.0     # fire SHORT above
STOCH_EXTREME_DWELL_BARS = 1             # bars spent past threshold before firing (backtest may retune)
STOCH_EXTREME_TIMEFRAME = '15m'
STOCH_EXTREME_COOLDOWN_HOURS = 6         # per token+direction
STOCH_EXTREME_STALENESS_SEC = 2700       # candle staleness guard (15m + collector lag)
STOCH_EXTREME_CONF_BASE = 70              # base confidence
STOCH_EXTREME_CONF_CAP = 88               # ceiling; depth bonus = points past threshold, capped here
```

## 5. Naming / wiring (add-signal skill)

| Item | Value |
|------|-------|
| Script | `scripts/signals/stoch_extreme.py` |
| signal_type | `stoch_extreme_long` / `stoch_extreme_short` |
| source | `stoch-extreme+` / `stoch-extreme-` |
| Registry | `signals/__init__.py` → `{'name': 'stoch_extreme', ...}` |
| Layer 2 | `signal_schema.py` `add_signal()` comp checks for both sources + `_reversion_exempt` add |
| Compactor | `signal_compactor.py` `SIGNAL_SOURCE_WEIGHTS` → 1.0 both sides |
| Slow set | yes (scans all tokens on 15m candles) → `_SLOW_SIGNALS` |

## 6. Backtest plan (signal-lab Step 4)

- **Universe**: top 10 coins by 14d quote volume in `candles.db` —
  BTC, ETH, SOL, ZEC, XRP, BNB, HYPE, NEAR, ENA, DOGE (computed, not hand-picked).
- **Window**: last 14 days of data (exact ts range recorded in run metadata).
- **Grid**: 3 param sets (300/30, 250/20, 500/50) × 5 dwell (1, 2, 3, 5, 10 bars)
  × 3 timeframes (1m, 15m, 1h) × 3 exit systems (pm, trail, atr) = 135 cells.
- **Pass bar** (signal-lab): n ≥ 20 trades, WR > 52%, avg net > 0.05% (fee
  coverage), total net > 0 — reported honestly per cell, no cherry-picking.
- **Audit artifacts**: `brain/backtests/2026-12-30_stoch-extreme/` holds
  `run_meta.json` (params, window, coins, git SHA), `results.json` (full grid),
  `results.csv` (flat), `report.md` (readable summary).

## 7. Rollout (add-signal Steps 5–8 + automatic-implementation)

1. Built with flags **OFF** — ships as shadow-ready.
2. bug_hunter audit of all touched files (mandatory).
3. Backtest results presented to CEO; independent verification per AGENTS.md
   before any enable.
4. Enable = flip 3 constants + restart pipeline (signal-detection vs execution
   timing gotcha: restart after committing signal changes).
5. Paper-collect 2 weeks; WR < 45% after 20 trades → disable.
