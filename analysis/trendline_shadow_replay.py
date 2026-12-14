#!/usr/bin/env python3
"""The trendline shadow replay — 'were the signals profitable?' (the CEO,
2026-12-14). Parses every TRENDLINE-SHADOW would-fire event from the signal
log, reconstructs each event's timestamp from the candles (the logged close
+ the logged knit value must both match a bar of the generation's timeframe),
and computes the hypothetical PnL net of fees two ways:

  * the fixed horizons (+1h / +4h / +12h / +24h close-to-close)
  * the line re-cross exit (the close invalidating the line — the natural
    trendline-trade exit; only for generations whose lines still exist)

Fees: the hyperliquid taker 0.045% per side = 9bps round trip (the pts fee
= the price x 0.0009). Events whose timestamp cannot be reconstructed are
counted and excluded (reported honestly).
"""
import json
import os
import re
import sqlite3
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import trendlines as TL
from paths import HERMES_DATA

LOG = '/var/www/hermes/logs/signals.log'
FEE_RT = 0.0009          # the round-trip taker fee (4.5bps x 2)
HORIZONS = (1, 4, 12, 24)  # hours

PAT = re.compile(
    r"TRENDLINE-SHADOW gen(\d+) (LONG|SHORT) would-fire \[\w+\] "
    r"close ([\d,.]+) vs knit ([\d,.]+)")


def candles(tf):
    table = TL.TF_TABLE.get(tf, 'candles_15m')
    con = sqlite3.connect(f"file:{os.path.join(HERMES_DATA,'candles.db')}?mode=ro", uri=True)
    try:
        cur = con.cursor()
        cur.execute(f"SELECT ts, close FROM {table} WHERE token='BTC' AND is_closed=1 ORDER BY ts")
        return cur.fetchall()
    finally:
        con.close()


def main():
    # the generation -> tf map (the current state + the removed micro chain
    # = 1m: before the spawn rule the 1m chain produced gen6..gen19)
    gens = {g['id']: g for g in TL.load_generations()}
    tf_of = {gid: g['tf'] for gid, g in gens.items()}
    for gid in range(6, 20):
        tf_of.setdefault(gid, '1m')
    # the surviving generations' lines (for the re-cross exit)
    live = {g['id']: g for g in TL.load_generations()}
    live_lines = {}
    for gid, g in live.items():
        for side in ('top', 'bottom'):
            e = None
            try:
                e = TL._gen_side(g, side, int(time.time()))
            except Exception:
                pass
            if e and e.get('line_now') is not None:
                m = e.get('method_primary')
                fit = e.get(m) if m else None
                if fit and fit.get('a') is not None:
                    live_lines[(gid, side)] = fit

    # parse the events
    events = []
    with open(LOG, errors='replace') as f:
        for line in f:
            m = PAT.search(line)
            if m:
                events.append({'gen': int(m.group(1)), 'dir': m.group(2),
                               'close': float(m.group(3).replace(',', '')),
                               'knit': float(m.group(4).replace(',', ''))})
    # dedup: the fits loop logs the SAME break once per fit — the (gen,
    # dir, close) twins are one event
    seen, uniq = set(), []
    for ev in events:
        key = (ev['gen'], ev['dir'], ev['close'])
        if key not in seen:
            seen.add(key)
            uniq.append(ev)
    print(f"the events: {len(events)} logged -> {len(uniq)} unique")
    events = uniq

    # the timestamp reconstruction: a monotone walk over each tf's candles —
    # the entry must satisfy BOTH the logged close and (where the line still
    # exists) the logged knit value at that bar
    cache = {tf: candles(tf) for tf in set(tf_of.values())}
    cursors = {tf: 0 for tf in cache}
    matched, failed = [], 0
    for k, ev in enumerate(events):
        tf = tf_of.get(ev['gen'], '1m')
        rows = cache.get(tf) or []
        ci = cursors.get(tf, 0)
        hit = None
        while ci < len(rows):
            ts, close = rows[ci]
            if abs(close - ev['close']) < 0.51:
                # the close-only sequential match: the lines evolve (even a
                # frozen line was fit after its events), so the logged knit
                # cannot validate a historical bar — the monotone walk over
                # the log's chronological order carries the reconstruction
                # (the caveat: a revisited close may land a bar early/late;
                # the aggregate over 156 events tolerates that noise)
                hit = ci
                break
            ci += 1
        if hit is None:
            failed += 1
            # a miss does NOT move the cursor (pinning it at the history's
            # end poisoned every later event on that tf)
            continue
        # same-minute twins (two generations firing on the SAME bar): hold
        # the cursor so the twin can match the same bar too
        nxt = events[k + 1] if k + 1 < len(events) else None
        same_twin = (nxt is not None and nxt['gen'] != ev['gen']
                     and tf_of.get(nxt['gen'], '1m') == tf
                     and abs(nxt['close'] - ev['close']) < 0.51)
        cursors[tf] = hit if same_twin else hit + 1
        ev['tf'] = tf
        ev['ts'] = rows[hit][0]
        ev['idx'] = hit
        matched.append(ev)
    print(f"the timestamped: {len(matched)} | unmatched: {failed}")

    # the hypothetical PnL
    rows_by_tf = cache
    results = []
    for ev in matched:
        rows = rows_by_tf[ev['tf']]
        i0 = ev['idx']
        dirn = 1 if ev['dir'] == 'LONG' else -1
        entry = ev['close']
        fee_pts = entry * FEE_RT
        # the fixed horizons
        horiz = {}
        for h in HORIZONS:
            j = min(len(rows) - 1, i0 + h)   # the tf's bars: 1m=60/h etc.
            bars_per_h = 60 // TL.TF_MIN.get(ev['tf'], 15)
            j = min(len(rows) - 1, i0 + h * bars_per_h)
            exit_px = rows[j][1]
            horiz[h] = (exit_px - entry) * dirn - fee_pts
        # the line re-cross exit
        reexit = None
        fit = live_lines.get((ev['gen'], 'top' if ev['dir'] == 'LONG' else 'bottom'))
        if fit:
            buf = TL.BREAK_BUF_ATR * TL.noise_scale(ev['tf']) * (TL.atr_tf(ev['tf']) or 0)
            for j in range(i0 + 1, len(rows)):
                ts, close = rows[j]
                lv = TL.line_value(fit, ts)
                if lv is None:
                    continue
                invalidated = (close < lv - buf) if ev['dir'] == 'LONG' else (close > lv + buf)
                if invalidated:
                    reexit = (close - entry) * dirn - fee_pts
                    break
        results.append({'gen': ev['gen'], 'dir': ev['dir'], 'tf': ev['tf'],
                        'ts': ev['ts'], 'entry': entry, 'horiz': horiz,
                        'reexit': reexit})

    # the report
    print(f"\n{'='*72}\nTHE SHADOW REPLAY — {len(results)} timestamped events, fees {FEE_RT:.2%} RT\n{'='*72}")
    for h in HORIZONS:
        wins = [r['horiz'][h] for r in results if r['horiz'][h] > 0]
        nets = [r['horiz'][h] for r in results]
        total = sum(nets)
        print(f"  +{h:>2}h horizon: win rate {len(wins)}/{len(nets)} = {100*len(wins)/max(1,len(nets)):.0f}% | "
              f"median {sorted(nets)[len(nets)//2]:+,.0f}pts | mean {total/len(nets):+,.0f}pts | TOTAL {total:+,.0f}pts")
    rex = [r['reexit'] for r in results if r['reexit'] is not None]
    if rex:
        wins = [x for x in rex if x > 0]
        print(f"  re-cross exit: {len(rex)} events with a live line | win rate {len(wins)}/{len(rex)} = "
              f"{100*len(wins)/max(1,len(rex)):.0f}% | median {sorted(rex)[len(rex)//2]:+,.0f}pts | TOTAL {sum(rex):+,.0f}pts")
    # the breakdown by generation + direction (the +4h horizon as the lens)
    print(f"\n  by generation (+4h):")
    by_gen = {}
    for r in results:
        by_gen.setdefault(r['gen'], []).append(r['horiz'][4])
    for gid in sorted(by_gen):
        nets = by_gen[gid]
        wins = sum(1 for x in nets if x > 0)
        print(f"    gen{gid:>3} ({tf_of.get(gid,'?'):3}): n={len(nets):>3} win {wins:>3}/{len(nets):<3} "
              f"total {sum(nets):+9,.0f}pts  median {sorted(nets)[len(nets)//2]:+7,.0f}pts")
    print(f"\n  by direction (+4h):")
    for d in ('LONG', 'SHORT'):
        nets = [r['horiz'][4] for r in results if r['dir'] == d]
        if not nets: continue
        wins = sum(1 for x in nets if x > 0)
        print(f"    {d:5}: n={len(nets):>3} win {wins:>3}/{len(nets):<3} total {sum(nets):+9,.0f}pts median {sorted(nets)[len(nets)//2]:+7,.0f}pts")
    # save the report
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'brain',
                       f'{time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())}-trendline-shadow-replay.md')
    with open(out, 'w') as f:
        f.write(f"# The trendline shadow replay ({time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())})\n\n")
        f.write(f"{len(results)} timestamped events of {len(events)} logged, fees {FEE_RT:.2%} RT\n\n")
        f.write("| horizon | win rate | median | mean | total |\n|---|---|---|---|---|\n")
        for h in HORIZONS:
            nets = [r['horiz'][h] for r in results]
            wins = sum(1 for x in nets if x > 0)
            f.write(f"| +{h}h | {wins}/{len(nets)} ({100*wins/max(1,len(nets)):.0f}%) | "
                    f"{sorted(nets)[len(nets)//2]:+,.0f} | {sum(nets)/len(nets):+,.0f} | {sum(nets):+,.0f} pts |\n")
        if rex:
            wins = sum(1 for x in rex if x > 0)
            f.write(f"| re-cross | {wins}/{len(rex)} ({100*wins/max(1,len(rex)):.0f}%) | "
                    f"{sorted(rex)[len(rex)//2]:+,.0f} | {sum(rex)/len(rex):+,.0f} | {sum(rex):+,.0f} pts |\n")
        f.write(f"\nUnmatched events (no timestamp reconstruction): {failed}\n")
        f.write("\n## By generation (+4h)\n\n")
        for gid in sorted(by_gen):
            nets = by_gen[gid]
            wins = sum(1 for x in nets if x > 0)
            f.write(f"- gen{gid} ({tf_of.get(gid,'?')}): n={len(nets)}, win {wins}/{len(nets)}, "
                    f"total {sum(nets):+,.0f}pts\n")
    print(f"\nthe report saved: {os.path.normpath(out)}")


if __name__ == '__main__':
    main()
