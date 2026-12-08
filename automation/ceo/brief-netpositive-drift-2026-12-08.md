# BRIEF: T — last-200 signal analysis ×2 + the clamp-scope finding — "remind him we are going for net-positive" (2026-12-08)

## T's words (verbatim intent)
"Give him the previous analysis and this one, **remind him we are going for net-positive.**"
→ Two consecutive last-200 signal studies + a structural finding that points at the biggest
lever in the current book. The standing goal: NS1 (net $/trade 7d) > 0 sustained, philosophy
"every trade should be a winner — in expectancy" (T-approved 11-22).

## Analysis 1 — last-200 as of 2026-11-23 (parent-run, PG)
Net-positive signals (6, 71 trades): ai-trader-auto 6T 33%WR **+$0.64** · btc-pump-rider+ 32T
75%WR **+$0.29** · pump-chain+ 30T 53%WR +$0.10 · three jup-combos +$0.09.
Negative tail then: jup_yolo_mirrored −0.57 (71%WR fee-eaten) · atr-trend+ −0.49 · atr-trend−
−0.45 · r2v2-long3 −0.27. Book −1.71. Key read delivered to T: payoff, not WR, decides net
(ai-trader-auto 33%WR +$0.64 vs jup 71%WR −$0.57).

## Analysis 2 — last-200 as of 2026-12-08 (parent-run, PG; window 11-28→12-08)
**Net-positive signals (9, signal-sum +$2.27):** ai-trader-auto 8T 50%WR **+$1.70** ·
r2-trend+r2v2 combo +0.17 · **bb-squeeze+ 8T 25%WR +0.15** (payoff again) · r2v2-long3 +0.07
(FLIPPED positive from −0.27) · btc-pump-rider+,ema-reclaim +0.06 · jup+vbu +0.06 · jup-liq+
+0.03 · continuum combo +0.02 · r2v2-long6 +0.01. **Book total −$1.53.**
**Drift 11-23→12-08:** ai-trader-auto now THE #1 (+$1.70, all but one of the profitable
side's dollars); r2v2 family flipped positive (walks/clonehunts presumably landed in the gap);
bb-squeeze+ positive at 25%WR; **pump-chain+ flipped from +$0.10 to −$1.24**; rider shrank to
1 trade then came back (47T, see below).

## Analysis 3 — the negative-tail decomposition (parent-run, signal-level corrected)
Trade split: net-positive trades **+$7.85** vs net-negative **−$9.38** → −$1.53.
**SL-family ≈ −$8.6:** HML 25× **−$3.03** · atr_sl 23× −3.12 · manual_sl −1.05 · hard_sl −1.01.
**Fees $2.17/200.**
Top signal drags: **pump-chain+ 43T 37%WR −$1.24** · jup_yolo_mirrored 26T 65%WR −$0.69 ·
warrior-sr-confirm+ 5T 20%WR −$0.52 · **btc-pump-rider+ 47T 68%WR −$0.35 (gross +0.14 →
fees 0.49 eat it — the gross-positive/fee-negative pattern again)** · atr-trend+ −0.25 ·
volume-buildup− −0.25 · hedge −0.17 · atr-trend− −0.16.

## THE STRUCTURAL FINDING (the question T wants ruled)
**Stop-tighten clamp scope was reverted to 2 sources (jup_yolo_mirrored, volume-buildup-) on
11-20** (registered revert path, probe FAIL — parent reported it at the time). Of the −$3.03
HML drain in the current window:
- btc-pump-rider+ 12× **−1.35 UNCLAMPED** · pump-chain+ 5× **−0.76 UNCLAMPED** ·
  atr-trend/bb/warrior/continuation rest UNCLAMPED → **−$2.65 of −$3.03 sits OUTSIDE the clamp**
- only volume-buildup− 2× −0.26 CLAMPED.
The 11-20 verdict's integration note said: "wait for the 11-21 scope-widen eval, then extend
if eval passes."

## Questions to rule
1. **GAP STATUS CHECK (you've been adjudicating for 2 weeks — parent's session does not know
   what landed):** did `amplify-stoptighten-scope-widen` read at 11-21 and what was the
   disposition? Also quick status: 11-24 brake/interaction reads · 11-25 bb-squeeze reband ·
   11-28 walks (r2v2/jup/atrtrend-kill-adjacent) · 11-30 floor30/hl-copy · 12-01 linreg ·
   12-06 atr-trend− KILL bar (it shows 15T −0.16 now — did the bar fire?) · the v6 short-only
   restore from 11-23 (did it trade? dump side) · R2 tier state · brake margin (T never
   answered −0.55) · NS1/payoff current values from goal_metrics.
2. **THE LEVER: re-extend the stop-tighten clamp to cover btc-pump-rider+ + pump-chain+**
   (the two UNCLAMPED HML drains = −$2.65 of −$3.03 in-window). Rule: extend now (the eval's
   status permitting), or hold per the 11-20 note. If extend: exact scope list + revert.
   This directly attacks the biggest single drain in the current book — and it's the SAME
   clamp mechanism already KEEP-enforced (3/3 bars on the original sources).
3. **pump-chain+ at −$1.24 (43T, 37%WR):** its protection (winner-side-protection-review,
   do-not-cut) vs its current performance — does protection hold (the all-time/top-100
   evidence, payoff profile) or does the 14d/net bar force a demotion/weight cut? Rule with
   the number.
4. **Fee-eaten gross-positive pair** (rider gross +0.14→net −0.35; jup 65%WR −0.69): is the
   maker-entry walk (registered, was due 11-28) the answer, fewer-bigger, or nothing? Status
   + ruling.
5. **warrior-sr-confirm+ (5T 20%WR −$0.52):** adjudicate (bar or kill — n=5 tiny, but every
   dollar counts at our scale).
6. **The net-positive path, restated as of today:** NS1/payoff now vs the target, ranked
   $-per-day levers from THIS analysis (clamp re-extend ≈ the HML line; payoff program;
   fee attack; the negative-signal queue), each with owner/date. Remind: NS1 > 0 sustained is
   the north-star T is judging on.
Constraints: no blanket kills, protected flags, net-of-fees, token-day dedup, flag polarity,
speed mandate. Read-only — rulings + ranked list only.
