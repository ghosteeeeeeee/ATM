#!/usr/bin/env python3
"""backtest_turtle.py — honest backtest of the Turtle system (SOL).

Walks 1h bars grouped into 17:00-NY sessions (backfill_turtle_sessions).
Granularity = 1h (the deepest local data) — same-bar stop-outs and fills
resolve on 1h OHLC, which is CONSERVATIVE on noise vs a 1m replay but can
miss intra-hour stop touches (disclosed in the report).

Costs: FEE_RT + SLIP_RT (from backtest_retest_fade.py: 0.0009 + 0.0010).
Metric: net-of-cost expectancy per trade (house goal metric).

Usage: python3 backtest_turtle.py [--n 20] [--m 10] [--atr-len 20] [--mult 2.0]
"""
import argparse
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from turtle_core import TurtleState
import backfill_turtle_sessions as bts

FEE_RT = 0.0009    # round-trip taker fee (backtest_retest_fade.py)
SLIP_RT = 0.0010   # round-trip slippage
COST = FEE_RT + SLIP_RT


def build_sessions(token):
    """[(session_dict, [(ts,o,h,l,c)...])] chronological."""
    hourly = bts.load_hourly(token)
    groups = {}
    for ts, (o, h, l, c, v) in hourly:
        groups.setdefault(bts.session_start_epoch(ts), []).append(
            (ts, o, h, l, c))
    out = []
    for ss in sorted(groups):
        bars = groups[ss]
        out.append(({
            'session_start': ss,
            'open': bars[0][1],
            'high': max(b[2] for b in bars),
            'low': min(b[3] for b in bars),
            'close': bars[-1][4],
        }, bars))
    return out


def run(token='SOL', n=20, m=10, atr_len=20, mult=2.0, side='long'):
    st = TurtleState(n=n, m=m, atr_len=atr_len, atr_mult=mult, side=side)
    sessions = build_sessions(token)
    trades = []          # {'entry_px','exit_px','entry_ts','exit_ts','ret','year'}
    pending = None       # open trade
    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    same_bar_stops = 0

    prev = None
    for sess, bars in sessions:
        if prev is not None:
            st.on_session(prev['high'], prev['low'], prev['close'])
        prev = sess
        for ts, o, h, l, c in bars:
            for kind, px in st.on_bar(o, h, l):
                if kind == 'ENTRY':
                    pending = {'entry_px': px, 'entry_ts': ts}
                elif kind == 'EXIT' and pending is not None:
                    gross = ((px - pending['entry_px']) / pending['entry_px']
                             if side == 'long' else
                             (pending['entry_px'] - px) / pending['entry_px'])
                    ret = gross - COST
                    year = datetime.fromtimestamp(
                        pending['entry_ts'], timezone.utc).year
                    trades.append({**pending, 'exit_px': px, 'exit_ts': ts,
                                   'ret': ret, 'year': year})
                    pending = None
                    same_bar_stops += (ts == trades[-1]['entry_ts'])
        # bars of session k processed after prev committed — done above

    # mark-to-market any open trade at the last close
    if pending is not None and prev is not None:
        gross = ((prev['close'] - pending['entry_px']) / pending['entry_px']
                 if side == 'long' else
                 (pending['entry_px'] - prev['close']) / pending['entry_px'])
        ret = gross - COST
        trades.append({**pending, 'exit_px': prev['close'],
                       'exit_ts': prev['session_start'], 'ret': ret,
                       'year': datetime.fromtimestamp(
                           pending['entry_ts'], timezone.utc).year,
                       'open': True})
        pending = None

    # ── stats (11.20 USDT notional, house size) ──
    SIZE = 11.20
    wins = [t for t in trades if t['ret'] > 0]
    losses = [t for t in trades if t['ret'] <= 0]
    n_tr = len(trades)
    exp = sum(t['ret'] for t in trades) / n_tr if n_tr else 0.0
    gross_win = sum(t['ret'] for t in wins) / len(wins) if wins else 0.0
    gross_loss = sum(t['ret'] for t in losses) / len(losses) if losses else 0.0
    payoff = abs(gross_win / gross_loss) if gross_loss else float('inf')
    for t in trades:
        equity += t['ret'] * SIZE
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)

    print(f'=== Turtle backtest  {token} {side.upper()}  N={n} M={m} ATR={atr_len}x{mult} '
          f'(1h bars, cost {COST*100:.3f}% RT) ===')
    span = (datetime.fromtimestamp(sessions[0][0]['session_start'], timezone.utc),
            datetime.fromtimestamp(sessions[-1][0]['session_start'], timezone.utc))
    print(f'sessions: {len(sessions)}  {span[0]:%Y-%m-%d} -> {span[1]:%Y-%m-%d}')
    print(f'trades: {n_tr}   same-bar stops: {same_bar_stops}')
    if n_tr:
        print(f'hit rate:      {len(wins)/n_tr*100:.1f}%  '
              f'({len(wins)}W / {len(losses)}L)')
        print(f'avg win:       {gross_win*100:+.3f}%')
        print(f'avg loss:      {gross_loss*100:+.3f}%')
        print(f'payoff:        {payoff:.2f}')
        print(f'EXPECTANCY:    {exp*100:+.3f}%/trade  = '
              f'{exp*SIZE:+.4f} USDT/trade @ {SIZE} USDT')
        print(f'total net:     {equity:+.2f} USDT   maxDD: {max_dd:.2f} USDT')
        print('per-year:')
        for y in sorted({t['year'] for t in trades}):
            yt = [t for t in trades if t['year'] == y]
            ye = sum(t['ret'] for t in yt) * SIZE
            yw = sum(1 for t in yt if t['ret'] > 0)
            print(f'  {y}: n={len(yt):3d}  WR={yw/len(yt)*100:5.1f}%  '
                  f'net={ye:+7.2f} USDT  '
                  f'exp={sum(t["ret"] for t in yt)/len(yt)*100:+.3f}%')
    return trades


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--token', default='SOL')
    ap.add_argument('--n', type=int, default=20)
    ap.add_argument('--m', type=int, default=10)
    ap.add_argument('--atr-len', type=int, default=20)
    ap.add_argument('--mult', type=float, default=2.0)
    ap.add_argument('--side', choices=['long', 'short'], default='long')
    a = ap.parse_args()
    run(a.token, a.n, a.m, a.atr_len, a.mult, a.side)
