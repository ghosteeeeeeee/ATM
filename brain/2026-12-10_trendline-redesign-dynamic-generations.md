# Trendline redesign — the dynamic trend-generation lifecycle (CEO, 2026-12-10)

The CEO's visual review of the dash (screenshot 03:49 UTC): only the orange
pair makes sense; the blue top is nonsense; the two-peak line should be its
own RED pair; the green bottom is wrong — and the core behavior:

> "as soon as a new trend is detected (new peaks and troughs) on each
> timeframe they show up and are actively tracked"

## What's on the dash now (the diagnosis)

| line | knit | why it's wrong |
|------|------|----------------|
| 🔵 B top | 54,923 **+324/h**, gap **−6,017** | the BOUNDED historical window's line PROJECTED to now and evaluated against today's price — its "ARMED" is meaningless (the false-positive danger the CEO named). The line should end where its trend ended. |
| 🔵 B bottom | 51,782 +204/h | the one blue line that "makes sense" — the breakout's support, honestly broken by the decline |
| 🟢 C top | 50,299 −84.8/h | the CONTENT is right (the CEO's two peaks 51,054→50,641) but it belongs to a **RED pair** — a distinct trend generation |
| 🟢 C bottom | 48,931 −374/h, 2 touches, gap −24, IMMATURE | wrong — a -touch immature line straddling the price |

Root structural cause: the pairs are STATIC dictated windows. A historical
window's fit keeps extrapolating into the present, so old trends fabricate
present-tense signals. The CEO wants the opposite: a DETECTOR.

## The design — trend generations (one lifecycle, self-referential)

Each PAIR = one trend generation:

```
spawn:  new swings on a TF form a new trend (new peaks/troughs)
        → fit the top (the recent peaks) + the bottom (the recent troughs)
        → the pair goes live, assigned the next color slot
life:   tracked every cycle — the fits re-knit from the generation's own
        window; the ACTIVE generation's status evaluates vs the price
end:    the price breaks the generation's own line (the trend ends)
        → the break IS the new-trend detection → the next generation spawns
```

- **The break machinery we already built is the detector** — no new
  concept: a generation's break (a) closes its status HONESTLY (BROKEN at
  its own break, not vs today's price) and (b) spawns the successor.
- **Colors = generations:** orange (gen 1, the decline) → blue (gen 2, the
  breakout) → **red (gen 3, the two-peak trend)** → green (gen 4, the
  newest developing) → the slots cycle when a 5th appears.
- **Bounded generations do not project:** the chart draws a historical
  generation's lines ONLY within [its t0, its break/now] — no more lines
  crossing the chart to fabricate gaps. `line_now`/gap/status for a CLOSED
  generation = the state at its end (historical), never vs the live price.
- **Per-TF detection** (the CEO's "on each timeframe): each generation
  records its TF (15m/5m/1m); swings forming on a TF are evaluated against
  that TF's ACTIVE generation first — a new trend on any TF spawns there
  and the pair inherits the TF's bar/ATR/wiggle math (already built).
- **Retirement:** the last 4 generations render (the older fade to the
  table only) — the chart stays readable.

## The current market, mapped

| gen | color | trend | state |
|-----|-------|-------|-------|
| 1 | orange | the decline channel (A, 15m) | CLOSED — broke 12-09 07:00 (the 6th-touch break) |
| 2 | blue | the breakout leg (B, 5m) | CLOSED — the price fell out of the channel (the B bottom's break) |
| 3 | **red** | the two-peak trend (51,054→50,641, the current major) | ACTIVE — its break = the reversal signal |
| 4 | green | the newest leg (1m) | ACTIVE/developing (the top correct, the bottom re-knits from the leg's swings) |

## Sequencing

The bug-hunter (`bug-hunter-trendlines`) is auditing these exact files right
now — its findings fold into this build (its BUG list + the clean list =
the base). Build order after its verdict:

1. `trendlines.py`: the generation state (spawn/life/end), the closed-
   generation rule (no projection, the historical status), the color slots.
2. The detector loop (per TF, the swing formation → the spawn).
3. `ladder.html`: the draw stops at the generation's end; the table groups
   by generation with the colors; the red pair appears.
4. The signal: the ACTIVE generations only (the closed ones can't fire).
5. The test: the lifecycle (spawn→break→spawn), the no-projection rule,
   the current four generations' states.
6. Screenshot verification + the battery + commit.
