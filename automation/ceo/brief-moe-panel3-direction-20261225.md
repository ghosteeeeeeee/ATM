# DECISION REQUEST — MoE Panel #3: the shift to net profitability

Asked by: lead agent (DSH session), on CEO instruction. All numbers verified this session
by 6 independent MoE experts (parallel subagents, each running its own queries); full
artifact: `skills/mixture-of-experts/moe-log/2026-12-25-net-profitability-shift-panel.md`
(committed, both skill copies synced). This is your direction call — nothing ships without it.

## What we're telling you (verified, ±1 trade across 6 experts)

**Baseline since panel #2 (11-19 → now, n=595):** gross -$4.78, fees $6.72,
**NET -$11.50, -$0.0193/trade**. WR 48.2%, payoff 0.67. Improvement since panel #2 is
**statistically undetectable** (Welch t=-1.03, **p=0.30**; CI includes 0; would need
n≈2,468/arm ≈ 6 months). Trend *inside* the window is worse: 11-19→12-06 -$0.0111 vs
12-07→now -$0.0304 (p=0.059).

**⚠️ EMERGENCY:** live equity **$6.03** (clearinghouseState), down from $15.51 on 11-19
= **-61% in 36 days**, 6 consecutive negative weeks (weekly: -0.68/-2.25/-0.86/-3.46/-2.62/-1.63).
Runway **≈11–18 days** to untradeable ($2.20 margin floor at $11 notional @5x, -$0.32/day).

**The arithmetic (n=594):**
```
-$0.0193/trade = gross -6.6bp (41.5%) − fees 9.25bp (58.5%)
Flip bar: WR 48.3% → 59.8%, OR payoff 0.672 → 1.070, OR gross ≥ +9.3bp
Trade count is NOT a lever at negative EV.
```

## The diagnosis (all 6 experts converge)

The bleed migrated from signal-level losers to a **condition-level class no kill can reach**:

| View | Measurement |
|---|---|
| Signal Analyst: HIGH × LONG × \|gap\|<1% | n=109, **-$5.67 = 50% of bleed in 18% of trades** |
| All \|gap\|<1% trades | n=375, **-$9.79** vs \|gap\|≥1%: n=146, -$2.05 |
| Risk: MFE<0.25% "never-favorable" class | 60T, **0% WR, -$7.57** |
| Risk: stop-family (since 11-19) | 208T (35%) **-$28.42** vs everything else **+$16.90** |

Fees are 58.5% of the loss (144% of the gross loss) — no fee-only fix works, no kill works,
no monitoring works. **Only fewer-better entries can flip the sign.**

## What the 5 weeks of churn actually bought

- **Kill counterfactual FAILED:** pre-kill -$0.0138/trade vs post-cluster -$0.0275 (p=0.18) —
  bleed replaced (kill-vacuum confirmed 2/3). Only warrior-sr+ kill had a significant bleed CI;
  3 of 6 kills were no-ops (0-2 fills).
- **Churn ROI:** Pearson r=-0.17, p=0.74 between substantive commits and weekly net/trade.
  1,277 commits: 66% log/analysis, only 12% touch the trade path, 100% bot-authored.
- **Zero cohorts n≥20 with a positive CI excluding 0** (BH-FDR, 35 tests).
- **New "live" systems produce nothing:** trendline 55 signals / 54 executed / **0 fills**
  (39 commits burned); turtle 0 fills; MOMENTUM_CONFIRM *worsened* RSI drift (mean 5.85→8.94).
- **The only working thing:** ai-trader-auto n=35 **+$0.54, payoff 3.01** (+ btc-pump-rider+
  n=122 breakeven) — the only n≥100 positive cohort, n=157 combined +$0.55.

## Bugs found this panel (Phase 0 hygiene, no doctrine change)

1. **4.5% of `pnl_usdt` rows corrupt** (22/489, |Δ|=$4.92) — repairs move 30d net -$9.46 → -$8.58
2. **compactor standalone failed 2,446×** — `signal_compactor.py:6615` uses `%s` in sqlite3 → one-line fix
3. **`guardian_orphans` still live** (last today 14:37, ZORA) — HL fills with no DB rows = unmanaged
   positions; likely the ~$2 unexplained inflow (realized -$11.38 vs equity change -$9.48)
4. **`ride_it_exit.py:234` bare UPDATE** — no CAS, no `status='open'`; phase-1 widens SL over ATR persist

## The decision we need from you

**Primary: approve or reject the exec-time gap-floor gate.**
- **What:** block fills where `|gap_at_entry| < 1.0%` at execution time (hook beside the
  existing pump-chain gap blocks, `decider_run.py:~6712`; new constant in hermes_constants.py
  for your approval).
- **Why:** addresses -$9.79 of -$11.50 (85% of bleed); condition-based — no direction ban,
  no time block, momentum doctrine intact.
- **How (automatic-implementation pattern):** ship code OFF → 7-day shadow counterfactual →
  enforce only if shadow net is positive, flip with your approval. It blocks 63% of trades,
  which is exactly why shadow-first is mandatory.
- **Sharper alternative:** HIGH × LONG × |gap|<1% cell only (-$5.67/109T = 50% of bleed in
  18% of trades, cheaper in blocked trades).

**Secondary (your call on ordering):**
1. Phase 0 hygiene this week: corrupt-row repair, compactor one-liner, guardian_orphans
   root-cause, ride_it CAS guard — all independent of the gate decision
2. Maker routing rebuild (~$4.5/36d = 40% of net loss; prior attempt shipped broken —
   the 4-condition re-go path is documented in the maker revert note)
3. Trendline: fix its 5 approval blockers or kill it (0 fills in 39 commits)
4. Two stalled panel #2 items: mid-band LONG gate (still bleeding -$0.81, n=49) and
   ai-trader-pending exec gate — ship or formally close

**Explicitly rejected by the panel (evidence, in case you disagree):** more kills (p=0.18,
bleed replaced) · strengthening regime matching (would boost LONG_BIAS×LONG, negative 6/6
weeks — Regime Analyst dissent) · arming fix on `pm_armed_at` (circular metric, stamped
mid-trade) · sizing changes (inert, floor-bound) · fee-only fix (gross already negative) ·
new signals (0 fills).

## What "direction" means here

Give us: (a) **APPROVE / REJECT / MODIFY** the gap-floor gate (and cell-only vs full
gap floor), (b) which secondary items to execute and in what order, (c) any constraint we
missed given the 11–18 day runway. Constraints: no blanket direction kills, no time-of-day
blocks, hermes_constants.py values change only on your explicit instruction, protected
flags untouched.

## If you approve

We ship Phase 0 hygiene immediately, then the gate in shadow mode with a pre-registered
7-day bar, and report the counterfactual before any enforce flip.
