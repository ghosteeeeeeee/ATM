#!/usr/bin/env python3
"""armed-vs-stalled metadata census — which entry field separates reach>=0.40%?

Rationale: steer-004 arm gap (-16.1pp vs BE) is the systemic lever; entry-side
one-feature tests are heavily mined (staleness/gap/volume/speed/momentum/rsi_drift/
regimes all rejected) but a full multi-field census with multiplicity discipline
has not been run. Diagnostic only — ships nothing.

Multiple-comparison rule: Bonferroni alpha = 0.05 / n_tests. Any hit must also
hold sign OOS (7d vs prior-7d split of the 14d window) before it is a candidate.
pnl units: none needed (no pnl in this census).
"""
import sys, json, math
sys.path.insert(0, '/root/.hermes/scripts')
import psycopg2

NUMERIC = ['rsi_14', 'rsi_exec', 'z_score', 'volume_spike', 'gap_at_entry',
           'bb_position', 'macd_hist', 'btc_score', 'rsi_drift', 'macd_value']
CATEG = ['btc_regime', 'coin_regime', 'wave_phase', 'z_score_tier', 'is_stale']


def load(days=14):
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT mfe_pct, pnl_usdt, close_time, _signal_metadata
        FROM trades
        WHERE status='closed' AND mfe_pct IS NOT NULL
          AND close_time > NOW() - INTERVAL '%d days'
    """ % days)
    rows = []
    for mfe, pnl, ct, meta in cur.fetchall():
        m = meta or {}
        rows.append({
            'armed': float(mfe) >= 0.40,
            'pnl': float(pnl),
            'ts': ct,
            'f': {k: (float(m[k]) if isinstance(m.get(k), (int, float)) else m.get(k))
                  for k in NUMERIC + CATEG},
        })
    conn.close()
    return rows


def welch(a, b):
    na, nb = len(a), len(b)
    if na < 5 or nb < 5:
        return None, None
    ma, mb = sum(a) / na, sum(b) / nb
    va = sum((x - ma) ** 2 for x in a) / (na - 1)
    vb = sum((x - mb) ** 2 for x in b) / (nb - 1)
    se = math.sqrt(va / na + vb / nb)
    if se == 0:
        return None, None
    t = (ma - mb) / se
    # normal approx p (two-sided); n>=5 per arm, fine for a screen
    p = math.erfc(abs(t) / math.sqrt(2))
    return t, p


def chi2_2xk(table):
    # table: {cat: [armed_n, stalled_n]}
    cats = list(table)
    row = [sum(table[c][0] for c in cats), sum(table[c][1] for c in cats)]
    if row[0] < 5 or row[1] < 5:
        return None, None
    stat, dof = 0.0, len(cats) - 1
    for c in cats:
        exp_a = row[0] * sum(table[c]) / (row[0] + row[1])
        exp_s = row[1] * sum(table[c]) / (row[0] + row[1])
        for obs, exp in ((table[c][0], exp_a), (table[c][1], exp_s)):
            if exp > 0:
                stat += (obs - exp) ** 2 / exp
    # p from chi2 with dof via regularized gamma (survival); use series approx
    # for small dof (1-4) we only need rough screen — Wilson-Hilferty
    if dof <= 0:
        return stat, 1.0
    x = stat / dof
    # Wilson–Hilferty approx
    z = (x ** (1 / 3) - (1 - 2 / (9 * dof))) / math.sqrt(2 / (9 * dof))
    p = 0.5 * math.erfc(z / math.sqrt(2))
    return stat, p


def census(rows, label, alpha):
    armed = [r for r in rows if r['armed']]
    stalled = [r for r in rows if not r['armed']]
    out = {'label': label, 'n_armed': len(armed), 'n_stalled': len(stalled),
           'numeric': {}, 'categ': {}, 'hits': []}
    for k in NUMERIC:
        a = [r['f'][k] for r in armed if isinstance(r['f'].get(k), (int, float))]
        b = [r['f'][k] for r in stalled if isinstance(r['f'].get(k), (int, float))]
        t, p = welch(a, b)
        if p is None:
            continue
        out['numeric'][k] = {'t': round(t, 3), 'p': round(p, 5),
                             'armed_mean': round(sum(a) / len(a), 4),
                             'stalled_mean': round(sum(b) / len(b), 4),
                             'na': len(a), 'nb': len(b)}
        if p < alpha:
            out['hits'].append({'field': k, 'kind': 'numeric', 'p': p, 't': t})
    for k in CATEG:
        cats = sorted({r['f'].get(k) for r in rows if r['f'].get(k) is not None},
                      key=str)
        table = {c: [sum(1 for r in armed if r['f'].get(k) == c),
                     sum(1 for r in stalled if r['f'].get(k) == c)] for c in cats}
        stat, p = chi2_2xk(table)
        if p is None:
            continue
        out['categ'][k] = {'chi2': round(stat, 3), 'p': round(p, 5),
                           'table': {str(c): table[c] for c in cats}}
        if p < alpha:
            out['hits'].append({'field': k, 'kind': 'categ', 'p': p, 'chi2': stat})
    return out


def selfcheck():
    # deterministic fixture: field with zero separation must not hit; strong field must
    import random
    random.seed(7)
    rows = []
    for i in range(120):
        armed = i % 2 == 0
        rows.append({'armed': armed, 'pnl': 0.0, 'ts': None,
                     'f': {'rsi_14': 50 + (5 if armed else -5) + random.gauss(0, 1),
                           'z_score': random.gauss(0, 1), 'volume_spike': 0.5,
                           'gap_at_entry': 0.1, 'bb_position': 0.5, 'macd_hist': 0.0,
                           'btc_score': 50.0, 'rsi_drift': 2.0, 'macd_value': 0.0,
                           'rsi_exec': 50.0, 'btc_regime': 'BULL_TREND',
                           'coin_regime': 'LONG_BIAS', 'wave_phase': 'flat',
                           'z_score_tier': 'neutral', 'is_stale': False}})
    res = census(rows, 'fixture', 0.05 / 15)
    assert res['n_armed'] == 60 and res['n_stalled'] == 60, 'split wrong'
    assert any(h['field'] == 'rsi_14' for h in res['hits']), 'strong field missed'
    assert not any(h['field'] == 'z_score' for h in res['hits']), 'noise field hit'
    # Bonferroni must be applied: alpha passed in
    assert res['numeric']['rsi_14']['p'] < 0.05 / 15
    print('SELFCHECK PASS: split, strong-field hit, noise-field miss, bonferroni')


if __name__ == '__main__':
    if '--selfcheck' in sys.argv:
        selfcheck()
        sys.exit(0)
    rows = load(14)
    alpha = 0.05 / (len(NUMERIC) + len(CATEG))
    full = census(rows, '14d full', alpha)
    # OOS split: last 7d vs prior 7d (sign stability of any full-window hit)
    import datetime
    cut = max(r['ts'] for r in rows) - datetime.timedelta(days=7)
    recent = [r for r in rows if r['ts'] > cut]
    older = [r for r in rows if r['ts'] <= cut]
    r_recent = census(recent, '7d recent', alpha)
    r_older = census(older, '7d older', alpha)

    print(f"14d n={len(rows)} armed={full['n_armed']} stalled={full['n_stalled']} "
          f"bonferroni_alpha={alpha:.5f}")
    print('\n-- numeric (armed vs stalled mean) --')
    for k, v in sorted(full['numeric'].items(), key=lambda kv: kv[1]['p']):
        mark = ' *HIT*' if v['p'] < alpha else ''
        print(f"  {k:14s} p={v['p']:.5f} t={v['t']:+.2f} "
              f"armed={v['armed_mean']:+.4f} stalled={v['stalled_mean']:+.4f} "
              f"n={v['na']}/{v['nb']}{mark}")
    print('\n-- categorical --')
    for k, v in sorted(full['categ'].items(), key=lambda kv: kv[1]['p']):
        mark = ' *HIT*' if v['p'] < alpha else ''
        print(f"  {k:14s} p={v['p']:.5f} {v['table']}{mark}")
    print('\n-- hits after Bonferroni --')
    if not full['hits']:
        print('  NONE — no entry field separates armed from stalled at p<'
              f'{alpha:.5f}')
    for h in full['hits']:
        # OOS check: same direction in both halves?
        f = h['field']
        if h['kind'] == 'numeric':
            a_r = r_recent['numeric'].get(f)
            a_o = r_older['numeric'].get(f)
            if a_r and a_o:
                same = (a_r['t'] > 0) == (a_o['t'] > 0)
                print(f"  {f}: recent t={a_r['t']:+.2f} p={a_r['p']:.4f} | "
                      f"older t={a_o['t']:+.2f} p={a_o['p']:.4f} | "
                      f"sign_stable={same}")
            else:
                print(f"  {f}: OOS halves too small")
        else:
            print(f"  {f}: categorical hit — inspect table halves:")
            print(f"    recent {r_recent['categ'].get(f, {}).get('table')}")
            print(f"    older  {r_older['categ'].get(f, {}).get('table')}")
    # winners impact read: for any hit, what share of WINNING armed trades are in
    # the "bad" cell (would a block kill winners?)
    print('\n-- winners exposure (only if hits) --')
    winners = [r for r in rows if r['armed'] and r['pnl'] > 0]
    print(f"  armed winners n={len(winners)}")
    out = {'timestamp': datetime.datetime.utcnow().isoformat() + 'Z',
           'alpha': alpha, 'n': len(rows),
           'armed': full['n_armed'], 'stalled': full['n_stalled'],
           'numeric': full['numeric'], 'categ': full['categ'],
           'hits': full['hits'],
           'oos_recent_hits': r_recent['hits'], 'oos_older_hits': r_older['hits']}
    with open('/root/.hermes/data/arm_stall_census_2027_01_02.json', 'w') as fh:
        json.dump(out, fh, indent=2, default=str)
    print('\nwritten: data/arm_stall_census_2027_01_02.json')
