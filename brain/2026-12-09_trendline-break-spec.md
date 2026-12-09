# Trendline Break module for ai-trader — SPEC v1 (2026-12-09)

CEO ask: "make ai-trader aware of trendlines... knit the BTC peaks from
7 Dec 03:45 UTC to 9 Dec 02:25 UTC, enter LONG at the break; knit the
bottoms from the break to present, enter SHORT when that line breaks.
A little wiggle room in case it is a fake-out. Trendline breaks can
foretell large moves."

Both instances below were reproduced from `candles_15m` (not from a
chart) — the spec is calibrated on them.

## 1. The two verified instances

**Line A — the PEAK line (LONG signal).** 25 local-extreme highs
(±2-bar), window 12-07 03:45 → 12-09 02:25 UTC:
- OLS knit: **value = 48,211 − 14.2 pts/h, R² = 0.313**
- **Break: first closed 15m bar closing above the line = 12-09 01:45,
  close 47,725 (line at 47,582, +143pts penetration)** → the LONG
- Counterfactual: 47,725 → 50,795 = **+3,070pts = +6.43% = +64% at 10x**
- HONEST NOTE: R² 0.313 is a WEAK fit — yet this is the winning line.
  A strict R² floor would have rejected the very example that worked.
  The spec therefore treats R² as a REPORTED quality number (not a
  hard gate) and leans on the break's own confirmation instead.

**Line B — the BOTTOM line (SHORT signal).** 6 local-extreme lows
(±2-bar), window 12-09 02:25 (the break) → 12-09 15:45:
- OLS knit: **value = 46,742 + 228.4 pts/h, R² = 0.981** (the rally's
  lows sit tight on the line)
- **Current status: line at 50,055, price 50,795 → +740pts ABOVE =
  ARMED, NOT BROKEN.** The line rises ~228pts/h; the SHORT fires on
  the first closed 15m bar closing below the knit.

## 2. Detection (reuse, don't rebuild)

- **Swing points:** the codebase's existing ATR-zigzag (0.6×ATR(14),
  `structure_analysis.find_swings` / the same helper the Wyckoff +
  RSI-STRUCT sections use). The ±2-bar local-extrema above was the
  spec-time reproduction; the implementation uses the zigzag so all
  structure reads share one swing vocabulary.
- **Windows:** peaks = trailing lookback (default **48h**); bottoms =
  since the last peak-line break (the "from the break" rule).
- **Fit:** OLS over the swing set. Report n, slope (pts/h), R².
  Required direction: peaks → slope < 0 (a flat/rising peak set = no
  line, no signal); bottoms → slope > 0.
- **Min touches:** ≥ 3 swings per line (Line B has 6; a 2-point line
  is a draw, not a trade).
- **TF:** 15m (both verified instances; a 5m variant is a later knob).

## 3. The break + the wiggle room (the fake-out tolerance)

The CEO's "little wiggle room" applies on BOTH sides of the entry:

**Entry (the poke side):** the signal fires on the first CLOSED 15m
bar whose close is beyond the line by **≥ 0.1 × ATR(15)** — a small
penetration buffer so a 1-tick overflight doesn't fire. The entry is
AT THE BREAK CLOSE (no chase; the existing signal-path timing).

**Invalidation (the wiggle side):** after the signal fires, if price
CLOSES back through the line by **> 0.3 × ATR(15)** within **4 bars**
(the re-cross within the wiggle band) → the signal is CANCELLED (the
fake-out) and no trade opens / the open trade is closed at the line.
A subsequent fresh close-through = a NEW signal (the re-break — usually
the real move, the "thrownumber" shape).

- The wiggle band: **0.3 × ATR(15)** ≈ 70–90pts at today's ATR — the
  "little" room the CEO asked for; tunable as `TRENDLINE_WIGGLE_ATR`.
- The STOP when live: the line + the wiggle band, i.e. the
  invalidation level — structure-first: if a nearer structure stop
  exists (the standing rule), use the nearer; never an arbitrary %.
- R:R ≥ 1.0 real (the standing precheck) + the standard ATR target.

## 4. The stack (nothing new to invent)

- **Size:** $11.10 floor / 10x (the standing rule).
- **Gates (all existing, no new ones):** precheck (advisory), heat,
  MAX_OPEN, DailyFillCap, blacklist, regime — and the momentum gates:
  the BANANA knife blocks a SHORT break below 1m RSI 35; the LONG
  ceiling blocks a LONG break above ~75. A trendline break at RSI 30
  therefore WAITS (the standing BANANA rule) — that is the doctrine,
  not a bug.
- **Confluence:** the break is a STRUCTURAL source (one type). It
  passes the standard 2-source confluence, or runs standalone under
  `STANDALONE_BYPASS_SIGNALS` like the other structural signals.
- **The DailyFillCap brake** applies (it is blocking everything today).

## 5. Build shape (the smallest honest diff)

1. **`scripts/trendlines.py`** — pure functions:
   `knit(swings, t0, t1) -> (a, b, r2, n)` (OLS + the direction check),
   `break_check(knit, price_close, atr15) -> 'none'|'above'|'below'`
   (+ the wiggle state machine: `fired / cancelled / re-broke`).
   Both are unit-testable without the DB (the check suite pattern of
   this week).
2. **The signals:** `scripts/signals/trendline_break_long.py` /
   `_short.py` following the existing signal-file contract (loaded by
   `signals_runner`; the detection runs on the close of each 15m bar).
3. **Shadow first (the standard rollout):** ship the detector +
   a log-only line `TRENDLINE-LONG/SHORT would-fire (break X vs knit
   Y, R², n)` for **7 days** — the two live lines reviewed daily —
   then the CEO flips it on. Revert = the constants off.
4. **Phase 2 (the "aware" part for the analyst):** the full-analysis
   §0 prints the live knit lines (the peak-line value, the bottom-line
   value, broken/arm status) so every check-in names them — the
   DIRECTIONAL-LEG line already names the rungs; this names the lines.
5. **Optional later:** arm a ladder rung AT the line (the conditional
   style) so the fill waits for the break's tick — the signal path
   alone is v1.

## 6. Open decisions (CEO)

1. **The wiggle semantics** — the spec's recommendation: the entry
   buffer 0.1×ATR + the cancellation re-cross 0.3×ATR/4 bars (above).
   Alternatives: enter on the RETEST of the line (later, safer) or
   enter immediately with a close-based stop (earlier, more fake-outs).
2. **The window for the peaks:** the trailing 48h (the example's
   ~47h) — or the last N swings (10–25)?
3. **The R² floor:** report-only (recommended — the winning example
   was 0.313) or a soft floor at 0.25?
4. **Shadow first** (recommended, 7 days) or live immediately?
5. **Line B's live status:** armed-not-broken — the spec ships the
   detector; the short fires on its own once the knit is re-crossed
   (no manual arming needed).

## 7. Appendix — the reproduction math

```
line A:  n=25  knit = 48,211 − 14.2·h  R²=0.313   break: 12-09 01:45 close 47,725
         counterfactual: +3,070pts (+6.43%, +64% @10x)
line B:  n=6   knit = 46,742 + 228.4·h R²=0.981   now: line 50,055 vs price 50,795
         → ARMED, NOT BROKEN; +740pts of headroom before the short
```
Reproduced from `candles_15m` on 2026-12-09 16:00 UTC; the swing rule
(±2-bar extremes) matched the CEO's chart timestamps within one 15m bar
(the visual break 02:25 vs the close-break 01:45).
