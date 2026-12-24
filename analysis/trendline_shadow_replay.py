#!/usr/bin/env python3
"""The trendline shadow replay — 'were the signals profitable?' (the CEO,
2026-12-14). Parses every TRENDLINE-SHADOW would-fire event from the signal
log, reconstructs each event's timestamp from the candles — a monotone
CLOSE-MATCH walk (the logged knit cannot validate a historical bar: even a
frozen line was fit after its events) — groups the re-fire episodes (one
persistent break re-logs at every wiggle expiry: that is ONE trade, not n),
and computes the hypothetical PnL net of fees:

  * the fixed horizons (+1h / +4h / +12h / +24h close-to-close); events
    younger than the horizon are EXCLUDED per horizon (counted as pending)
  * the line re-cross exit — the close invalidating the line, capped at +24h
    (the uncapped scan mixed 10-minute and 4-day holds); only generations
    whose lines are frozen at their close (the active pairs re-fit with data
    through now and would be judged against a line that didn't exist yet);
    events with no re-cross inside the cap are counted as censored

Fees: the hyperliquid taker 0.045% per side = 9bps round trip (the pts fee
= the price x 0.0009). Events whose timestamp cannot be reconstructed are
counted and excluded (reported honestly).
"""
import os
import re
import sqlite3
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import trendlines as TL
from paths import HERMES_DATA

LOG = '/var/www/hermes/logs/signals.log'
FEE_RT = 0.0009            # the round-trip taker fee (4.5bps x 2)
HORIZONS = (1, 4, 12, 24)  # hours
RE_CROSS_CAP_H = 24        # the re-cross scan cap (comparable to the horizons)

FIRE_PAT = re.compile(
    r"TRENDLINE-SHADOW gen(\d+) (LONG|SHORT) would-fire \[\w+\] "
    r"close ([\d,.]+) vs knit ([\d,.]+)"
    r"(?:.*?ts=(\d{4}-\d{2}-\d{2} \d{2}:\d{2}))?")
# the LIVE-mode emissions (the flip->now gap): "[trendline] LIVE gen48 SHORT
# emitted at 47,177 (knit 47,211, ols, touches=2)" — no ts, same fields
LIVE_PAT = re.compile(
    r"\[trendline\] LIVE gen(\d+) (LONG|SHORT) emitted at ([\d,.]+) "
    r"\(knit ([\d,.]+),")
CANCEL_PAT = re.compile(
    r"TRENDLINE-SHADOW gen(\d+) (LONG|SHORT) would-CANCEL")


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
    # = 1m: before the spawn rule the 1m chain produced gen6..gen20)
    gens = {g['id']: g for g in TL.load_generations()}
    tf_of = {gid: g['tf'] for gid, g in gens.items()}
    for gid in range(6, 21):
        tf_of.setdefault(gid, '1m')

    # the frozen lines of CLOSED generations (for the re-cross exit)
    live_lines = {}
    for gid, g in gens.items():
        if not g.get('end'):
            continue                      # the active pairs re-fit through now
        for side in ('top', 'bottom'):
            try:
                e = TL._gen_side(g, side, int(time.time()))
            except Exception:
                continue
            if e and e.get('line_now') is not None:
                m = e.get('method_primary')
                fit = e.get(m) if m else None
                if fit and fit.get('a') is not None:
                    live_lines[(gid, side)] = fit

    # the log in order: the fires + the wiggle-cancels (the cancels segment
    # the episodes — the log is chronological)
    fires, log_order = [], []          # log_order: ('f', i) / ('c', gen, dir)
    with open(LOG, errors='replace') as f:
        for line in f:
            m = FIRE_PAT.search(line) or LIVE_PAT.search(line)
            if m:
                fires.append({'gen': int(m.group(1)), 'dir': m.group(2),
                              'close': float(m.group(3).replace(',', '')),
                              'log_ts': (m.group(5) if len(m.groups()) >= 5
                                         and m.group(5) else None)})
                log_order.append(('f', len(fires) - 1))
                continue
            m = CANCEL_PAT.search(line)
            if m:
                log_order.append(('c', int(m.group(1)), m.group(2)))
    # dedup: the fits loop logs the SAME break once per fit — the (gen,
    # dir, close) twins are one event
    seen, keep = set(), set()
    for i, ev in enumerate(fires):
        key = (ev['gen'], ev['dir'], ev['close'])
        if key in seen:
            continue
        seen.add(key)
        keep.add(i)
    log_order = [x for x in log_order
                 if x[0] == 'c' or (x[1] in keep)]
    fires = [ev for i, ev in enumerate(fires) if i in keep]
    # the surviving fires' indices in the deduped list
    old_to_new = {old: new for new, old in enumerate(sorted(keep))}
    log_order = [('f', old_to_new[x[1]]) if x[0] == 'f' else x
                 for x in log_order]
    print(f"the fires: {len(keep)} unique (the fits-loop twins collapsed)")

    # the timestamp reconstruction: a monotone close-match walk per tf
    cache = {tf: candles(tf) for tf in set(tf_of.values())}
    cursors = {tf: 0 for tf in cache}
    matched, failed = 0, 0
    for k, ev in enumerate(fires):
        ev['matched'] = False
        tf = tf_of.get(ev['gen'], '1m')
        rows = cache.get(tf) or []
        ci = cursors.get(tf, 0)
        hit = None
        behind = False
        if ev.get('log_ts'):
            # the event logs its own ts (the fix): the exact bar, no
            # reconstruction needed; a malformed ts falls back to the
            # close-match walk below
            try:
                want = int(__import__('datetime').datetime.strptime(
                    ev['log_ts'], '%Y-%m-%d %H:%M').replace(
                        tzinfo=__import__('datetime').timezone.utc).timestamp())
            except ValueError:
                want = None
            if want is not None:
                for i in range(ci, len(rows)):
                    if rows[i][0] == want:
                        hit = i
                        break
                if hit is None:
                    # finding 8: a bar behind the cursor still resolves to
                    # its exact ts, but NEVER rewind the cursor (the later
                    # close-match events must not re-walk consumed bars)
                    for i in range(len(rows)):
                        if rows[i][0] == want:
                            hit = i
                            behind = True
                            break
        while hit is None and ci < len(rows):
            if abs(rows[ci][1] - ev['close']) < 0.51:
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
        nxt = fires[k + 1] if k + 1 < len(fires) else None
        same_twin = (nxt is not None and nxt['gen'] != ev['gen']
                     and tf_of.get(nxt['gen'], '1m') == tf
                     and abs(nxt['close'] - ev['close']) < 0.51)
        if not behind:
            cursors[tf] = hit if same_twin else hit + 1
        ev['tf'] = tf
        ev['ts'] = rows[hit][0]
        ev['idx'] = hit
        ev['matched'] = True
        matched += 1
    print(f"the timestamped: {matched} | unmatched: {failed}")

    # ── the episodes: one persistent break re-logs at every wiggle expiry —
    # that is ONE trade. A fire continues the open episode of its (gen, dir)
    # until a wiggle-CANCEL line or a gap > 3x that pair's wiggle window.
    # Caveat: a genuine re-break right after a CONFIRMATION (no cancel line
    # in the log) may merge into the previous episode — the direction
    # understates n, never inflates it.
    episodes, open_ep = [], {}
    wiggle_min = {}
    for ev in fires:
        tf = tf_of.get(ev['gen'], '1m')
        wiggle_min.setdefault(tf, TL.WIGGLE_BARS * TL.noise_scale(tf)
                              * TL.TF_MIN.get(tf, 15))
    for item in log_order:
        if item[0] == 'c':
            open_ep.pop((item[1], item[2]), None)
            continue
        ev = fires[item[1]]
        key = (ev['gen'], ev['dir'])
        ep = open_ep.get(key)
        gap_ok = (ep is None or ev.get('ts') is None
                  or ep.get('last_ts') is None
                  or (ev['ts'] - ep['last_ts']) / 60.0
                  <= 3 * wiggle_min.get(ev.get('tf', '1m'), 60))
        if ep is None or not gap_ok:
            ep = {'gen': ev['gen'], 'dir': ev['dir'], 'fires': []}
            episodes.append(ep)
            open_ep[key] = ep
        ep['fires'].append(ev)
        if ev.get('ts') is not None:
            ep['last_ts'] = ev['ts']
    # the episode's entry = its FIRST MATCHED fire (the conservative entry —
    # a real trader is in from the first fire, not the best re-fire)
    trades = []
    for ep in episodes:
        first = next((e for e in ep['fires'] if e.get('matched')), None)
        if first is None:
            continue
        trades.append({'gen': ep['gen'], 'dir': ep['dir'], 'ev': first,
                       'n_fires': len(ep['fires'])})
    print(f"the episodes: {len(trades)} independent trades "
          f"(from {matched} matched fires)")

    if not trades:
        print("no reconstructable trades — nothing to replay")
        return

    # the hypothetical PnL (per episode; the horizons skip the events that
    # haven't elapsed yet)
    results = []
    pending = {h: 0 for h in HORIZONS}
    censored = 0
    for tr in trades:
        ev = tr['ev']
        rows = cache[ev['tf']]
        i0 = ev['idx']
        dirn = 1 if ev['dir'] == 'LONG' else -1
        entry = ev['close']
        fee_pts = entry * FEE_RT
        bars_per_h = 60 // TL.TF_MIN.get(ev['tf'], 15)
        horiz = {}
        for h in HORIZONS:
            j = i0 + h * bars_per_h
            if j >= len(rows):
                pending[h] += 1
                continue
            horiz[h] = (rows[j][1] - entry) * dirn - fee_pts
        # the line re-cross exit (the frozen lines only, capped at +24h)
        reexit = None
        fit = live_lines.get((ev['gen'],
                              'top' if ev['dir'] == 'LONG' else 'bottom'))
        if fit:
            buf = TL.BREAK_BUF_ATR * TL.noise_scale(ev['tf']) * (TL.atr_tf(ev['tf']) or 0)
            cap = min(len(rows) - 1, i0 + RE_CROSS_CAP_H * bars_per_h)
            for j in range(i0 + 1, cap + 1):
                ts, close = rows[j]
                lv = TL.line_value(fit, ts)
                if lv is None:
                    continue
                invalidated = (close < lv - buf) if ev['dir'] == 'LONG' else (close > lv + buf)
                if invalidated:
                    reexit = (close - entry) * dirn - fee_pts
                    break
            if reexit is None:
                censored += 1
        results.append({'gen': ev['gen'], 'dir': ev['dir'], 'tf': ev['tf'],
                        'ts': ev['ts'], 'entry': entry, 'horiz': horiz,
                        'reexit': reexit, 'n_fires': tr['n_fires']})

    # ── the report ────────────────────────────────────────────────────────
    print(f"\n{'='*72}\nTHE SHADOW REPLAY — {len(results)} episodes "
          f"({matched} fires), fees {FEE_RT:.2%} RT\n{'='*72}")
    for h in HORIZONS:
        nets = [r['horiz'][h] for r in results if h in r['horiz']]
        if not nets:
            continue
        wins = sum(1 for x in nets if x > 0)
        pend = pending[h]
        print(f"  +{h:>2}h horizon: n={len(nets)}{f' ({pend} pending)' if pend else ''} | "
              f"win {wins}/{len(nets)} = {100*wins/len(nets):.0f}% | "
              f"median {sorted(nets)[len(nets)//2]:+,.0f}pts | "
              f"mean {sum(nets)/len(nets):+,.0f}pts | TOTAL {sum(nets):+,.0f}pts")
    rex = [r['reexit'] for r in results if r['reexit'] is not None]
    if rex:
        wins = sum(1 for x in rex if x > 0)
        print(f"  re-cross exit (<=24h): n={len(rex)}{f' ({censored} censored)' if censored else ''} | "
              f"win {wins}/{len(rex)} = {100*wins/len(rex):.0f}% | "
              f"median {sorted(rex)[len(rex)//2]:+,.0f}pts | TOTAL {sum(rex):+,.0f}pts")
    # the breakdown by generation + direction (the +4h horizon as the lens)
    print("\n  by generation (+4h):")
    by_gen = {}
    for r in results:
        if 4 in r['horiz']:
            by_gen.setdefault(r['gen'], []).append(r['horiz'][4])
    for gid in sorted(by_gen):
        nets = by_gen[gid]
        wins = sum(1 for x in nets if x > 0)
        print(f"    gen{gid:>3} ({tf_of.get(gid,'?'):3}): n={len(nets):>3} win {wins:>3}/{len(nets):<3} "
              f"total {sum(nets):+9,.0f}pts  median {sorted(nets)[len(nets)//2]:+7,.0f}pts")
    # the per-generation PnL across ALL horizons + the era/TF groups
    # (the CEO: "was there any difference in p&l per generation? were the
    # latter generations more profitable?")
    print("\n  by generation (all horizons):")
    print("    gen  tf      " + "".join(f"+{h:>2}h".rjust(10) for h in HORIZONS))
    by_gen_h = {}
    for r in results:
        for h in HORIZONS:
            if h in r['horiz']:
                by_gen_h.setdefault((r['gen'], r['tf']), {}).setdefault(h, []).append(r['horiz'][h])
    for (gid, tf) in sorted(by_gen_h):
        row = f"    {gid:>3}  {tf:5}   "
        for h in HORIZONS:
            nets = by_gen_h[(gid, tf)].get(h, [])
            row += (f"{sum(nets):>+9,.0f} " if nets else f"{'—':>10}")
        print(row)
    # the group aggregates: the micro era (the removed 1m chain, gen<=20)
    # vs the trend-level generations (>=21), and per timeframe
    print("\n  by era / timeframe (+24h):")
    groups = {'micro era (gen<=20, 1m)': [], 'trend-level (gen>=21)': []}
    per_tf = {}
    for r in results:
        if 24 in r['horiz']:
            groups['micro era (gen<=20, 1m)' if r['gen'] <= 20
                   else 'trend-level (gen>=21)'].append(r['horiz'][24])
            per_tf.setdefault(r['tf'], []).append(r['horiz'][24])
    for name, nets in list(groups.items()) + [(f'tf {k}', v) for k, v in sorted(per_tf.items())]:
        if not nets:
            continue
        wins = sum(1 for x in nets if x > 0)
        print(f"    {name:26}: n={len(nets):>3} win {wins:>3}/{len(nets):<3} "
              f"total {sum(nets):+9,.0f}pts median {sorted(nets)[len(nets)//2]:+7,.0f}pts")
    # the chronological halves (separates the era effect from the gen effect)
    ordered = sorted(results, key=lambda r: r['ts'] or 0)
    half = len(ordered) // 2
    print("\n  the chronological halves (+24h):")
    for name, chunk in (('first half', ordered[:half]), ('second half', ordered[half:])):
        nets = [r['horiz'][24] for r in chunk if 24 in r['horiz']]
        if not nets:
            continue
        wins = sum(1 for x in nets if x > 0)
        print(f"    {name:10}: n={len(nets):>3} win {wins:>3}/{len(nets):<3} "
              f"total {sum(nets):+9,.0f}pts median {sorted(nets)[len(nets)//2]:+7,.0f}pts")

    print("\n  by direction (+4h):")
    for d in ('LONG', 'SHORT'):
        nets = [r['horiz'][4] for r in results if r['dir'] == d and 4 in r['horiz']]
        if not nets:
            continue
        wins = sum(1 for x in nets if x > 0)
        print(f"    {d:5}: n={len(nets):>3} win {wins:>3}/{len(nets):<3} total {sum(nets):+9,.0f}pts "
              f"median {sorted(nets)[len(nets)//2]:+7,.0f}pts")

    # save the report
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'brain',
                       f'{time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())}-trendline-shadow-replay.md')
    with open(out, 'w') as f:
        f.write(f"# The trendline shadow replay ({time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())})\n\n")
        f.write(f"{len(results)} episodes from {matched} matched fires "
                f"({failed} unmatched excluded), fees {FEE_RT:.2%} RT; "
                f"the re-fire episodes grouped (one persistent break = one trade)\n\n")
        f.write("| horizon | n | win rate | median | mean | total |\n|---|---|---|---|---|---|\n")
        for h in HORIZONS:
            nets = [r['horiz'][h] for r in results if h in r['horiz']]
            if not nets:
                continue
            wins = sum(1 for x in nets if x > 0)
            f.write(f"| +{h}h | {len(nets)}{f' (+{pending[h]} pending)' if pending[h] else ''} | "
                    f"{wins}/{len(nets)} ({100*wins/len(nets):.0f}%) | "
                    f"{sorted(nets)[len(nets)//2]:+,.0f} | {sum(nets)/len(nets):+,.0f} | {sum(nets):+,.0f} pts |\n")
        if rex:
            wins = sum(1 for x in rex if x > 0)
            f.write(f"| re-cross <=24h | {len(rex)}{f' (+{censored} censored)' if censored else ''} | "
                    f"{wins}/{len(rex)} ({100*wins/len(rex):.0f}%) | "
                    f"{sorted(rex)[len(rex)//2]:+,.0f} | {sum(rex)/len(rex):+,.0f} | {sum(rex):+,.0f} pts |\n")
        f.write("\nUnmatched events (no timestamp reconstruction): "
                f"{failed}\n\n")
        f.write("Caveats: the timestamps come from a sequential close-match "
                "walk (a revisited close may land a bar early/late); a "
                "genuine re-break right after a confirmation may merge into "
                "the previous episode (understating n, never inflating it); "
                "the re-cross exit uses only FROZEN lines (the active pairs "
                "re-fit through now) and is capped at +24h.\n")
        f.write("\n## By generation (+4h)\n\n")
        for gid in sorted(by_gen):
            nets = by_gen[gid]
            wins = sum(1 for x in nets if x > 0)
            f.write(f"- gen{gid} ({tf_of.get(gid,'?')}): n={len(nets)}, win {wins}/{len(nets)}, "
                    f"total {sum(nets):+,.0f}pts\n")
    print(f"\nthe report saved: {os.path.normpath(out)}")


if __name__ == '__main__':
    main()
