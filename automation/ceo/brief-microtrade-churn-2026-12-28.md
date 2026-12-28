# BRIEF: T — analyze the past 50 trades: micro-churn, exit-too-early?, long-bias, short-stats (2026-12-28)

## T's words (verbatim intent)
"Can we analyze these previous trades (**ignore ai-trader-auto**) — it doesn't look like we're
actually trading. **Follow these trades for a few hours after for each** — looks like we take a
micro position and close a little while later (usually in loss somehow). **The same coin names
keep showing up — we're almost overtrading some of them but just churning. We always just exit
before the long actually plays through (for example). Also we are still heavily biased towards
longs for some reason and our short stats are in the toilet. It's obviously all linked.**
→ T pasted 50 rows (12-24→12-27, signals: jup_yolo_mirrored, continuum-osc+/trend+, atr-trend+,
btc-pump-rider+, bb-squeeze+, continuation+, grind-breakout-v2+, guardian_orphan ×1,
ai-trader-auto ×2 to IGNORE). The CEO must run the per-trade path analysis and rule the linked
system: exits, churn, direction mix, size.

## Parent's seeds (PG + candles 5m, window 12-24→12-28, signal <> ai-trader-auto — trust, spot-check)
- **56 trades, net −$0.56.** Direction: **LONG 52 : SHORT 4** (13:1 — T's bias read confirmed).
  Losers: LONG 18, SHORT 1.
- **Micro + short holds CONFIRMED:** median hold **53 min**, mean 90, min 0.5 min. Wins
  +$0.01…+$0.15 (max), losses −$0.02…−$0.17. "Close a little while later, usually in loss" —
  matches: 19/56 losers, small both sides.
- **Coin churn CONFIRMED:** BTC ×10, ADA ×4, then ×2s (SUSHI ICP ZEN NXPC MERL ETH ME PENGU IO
  RUNE) — ~30 distinct coins over 56 trades.
- **"Exit before it plays through" — REFUTED at every horizon** (in-direction move AFTER our
  exit): +4h avg **−0.02%** (4/56 >0.5% against) · +12h −0.03% (6/56) · +24h **−0.02%**
  (9/56 >0.5%, only 3 >1%). Our own winners' post-exit +4h = +0.02% (flat). Outliers exist
  (IO +1.11%, ADA +0.87%) but the AVERAGE post-exit path is ZERO — **we are not systematically
  leaving the run behind.** (Caveat: 4h/12h/24h windows; if T means multi-day plays, the CEO
  should test 48-72h on the subset with data.)
- **Direction stats (excl ai-trader):** LONG 30d 365T 52% WR **−$8.53** · SHORT 30d 64T 50%
  **−$2.57** · SHORT 7d 13T 46% −$0.23. Both sides bleed; longs carry 85% of the volume AND
  the bigger loss — "short stats in the toilet" = true but longs are worse in dollars.
- Window net −$0.56/56T ≈ −$0.01/trade at $11 notional — the fee+slippage floor eats micro wins.

## Questions to rule (decide + implement)
1. **Per-trade path walk of T's 50 (the ask):** for each trade: entry conditions (RSI/extreme
   at entry — the BANANA lesson: wrong conditions vs wrong exit), the in-trade path (did MFE
   reach X before stopping out? did the trail cut at +0.5% while ATR said more?), exit quality
   vs the +4h/+24h follow-through (parent's aggregate refutes early-exit — verify per-trade:
   how many individual trades DID exit before a >1% in-direction run, and were those
   identifiable at entry?). Classify each of the50: (a) entry-wrong, (b) exit-early,
   (c) correct-exit-but-micro-size, (d) churn (same coin re-entry within hours).
2. **The churn rule:** BTC ×10/ADA ×4 — is there a per-coin re-entry cooldown? (PENALTY_TOKENS
   exists — is it active for these?) Rule: add/adjust a same-coin re-entry cooldown (bar +
   revert) or prove churn is EV-neutral.
3. **The direction mix (52:4 in-window, LONG 85% of 30d volume):** attribution AGAIN but now
   with this window's data — birth vs admission vs execution; and SHORT 30d −$2.57: what is
   the short pipeline's actual problem (fewer fills, worse payoff, or both)? Rule ONE concrete
   direction correction with bar+revert, or rule the mix is downstream (the standing
   12-15 recheck outcome? — it was report-only; check what it said).
4. **"It doesn't look like we're actually trading":** $11 micro positions, ±$0.01-0.17 per
   trade — the NOTIONAL question has now been asked repeatedly and never answered. Put the
   concrete options in front of T one more time with today's numbers (what size turns this
   window's −$0.56 into meaningful green at the same edge), and rule what the system does
   while awaiting the answer (nothing changes automatically).
5. **The linkage claim ("it's obviously all linked"):** state the causal chain as the CEO
   sees it (long-bias → churn on same coins → micro exits → fee-floor → both-sides negative)
   or refute it with the numbers, then the ranked fixes.
6. Deliver: per-trade classification table for the50, decision table (ships now + revert), the
   notional options for T, 48h proofs.
Constraints: no blanket kills, protected flags, net-of-fees, token-day dedup, flag polarity,
speed mandate. Read-only consult — rulings the parent executes immediately.
