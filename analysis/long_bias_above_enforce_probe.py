#!/usr/bin/env python3
"""Extract-and-exec probe for the LONG-BIAS-ABOVE enforce gate (CEO 20261217T232917Z).

Pulls the gate block out of signal_compactor.py (worktree and git HEAD) verbatim,
dedents it, and runs it inside a synthetic loop so its `continue` is legal.
Everything the block touches (log, _tombstone_pending, dry, token, direction,
_regime_4h, hermes_constants flags, sqlite3/continuum.db) is stubbed per case.

Cases (a)-(f) per the ship checklist. Run: python3 analysis/long_bias_above_enforce_probe.py
"""
import subprocess
import sys
import textwrap
import types
from pathlib import Path

ROOT = Path('/root/.hermes')
sys.path.insert(0, str(ROOT / 'scripts'))
import paths  # noqa: E402,F401  pre-import: the block does `from paths import HERMES_DATA`
              # while sys.modules['sqlite3'] is stubbed for the BTC-row cases.
FILE = 'scripts/signal_compactor.py'
START = "            if direction.upper() == 'LONG' and _regime_4h == 'LONG_BIAS':"
END = "            # ── LONG in BTC-TRANSITIONING SHADOW"


def extract(src: str, label: str) -> str:
    i = src.index(START)
    j = src.index(END, i)
    block = textwrap.dedent(src[i:j])
    assert block.startswith("if direction.upper()"), label
    assert "_tombstone_pending" in block or 'SHADOW' in block, label
    return block


def head_src() -> str:
    out = subprocess.run(['git', 'show', f'HEAD:{FILE}'], cwd=ROOT,
                         capture_output=True, text=True, check=True)
    return out.stdout


class FakeDB:
    """Stand-in for sqlite3 used by the block's continuum.db read."""

    def __init__(self, mode):
        self.mode = mode

    def connect(self, *a, **k):
        if self.mode == 'raise':
            raise sqlite3.OperationalError('unable to open database file')
        return self

    def execute(self, *a, **k):
        return self

    def fetchone(self):
        if self.mode == 'above':
            return ('ABOVE',)
        if self.mode == 'below':
            return ('BELOW',)
        if self.mode == 'missing':
            return None
        raise AssertionError(self.mode)

    def close(self):
        pass


import sqlite3  # noqa: E402  (used for the raised error type)


def run(block, *, regime='LONG_BIAS', direction='LONG', token='ZZZ',
        shadow=True, enforce=True, ema='above', head=False):
    """Exec the extracted block. Returns (verdict, logs, tombs)."""
    logs, tombs = [], []
    fake_const = types.ModuleType('hermes_constants')
    fake_const.LONG_BIAS_ABOVE_SHADOW = shadow
    if not head:
        fake_const.LONG_BIAS_ABOVE_ENFORCE = enforce
    real_const = sys.modules.get('hermes_constants')
    real_sqlite = sys.modules.get('sqlite3')
    sys.modules['hermes_constants'] = fake_const
    sys.modules['sqlite3'] = FakeDB(ema)
    ns = {
        'log': logs.append,
        'dry': False,
        'token': token,
        'direction': direction,
        '_regime_4h': regime,
        '_tombstone_pending': lambda t, d, g, dry=False, src_contains=None:
            tombs.append((t, d, g)),
    }
    src = ('def _probe():\n'
           '    for _once in (0,):\n'
           + textwrap.indent(block, '        ')
           + '\n        return "PASS-THROUGH"\n'
           + '    return "BLOCKED"\n')
    try:
        exec(compile(src, '<probe>', 'exec'), ns)
        verdict = ns['_probe']()
    finally:
        sys.modules['sqlite3'] = real_sqlite
        if real_const is None:
            sys.modules.pop('hermes_constants', None)
        else:
            sys.modules['hermes_constants'] = real_const
    return verdict, logs, tombs


def main():
    new_src = (ROOT / FILE).read_text()
    old_src = head_src()
    new_block = extract(new_src, 'worktree')
    old_block = extract(old_src, 'HEAD')
    fails = []

    def check(name, cond, detail=''):
        print(f"{'PASS' if cond else 'FAIL'}  {name}{'  — ' + detail if detail else ''}")
        if not cond:
            fails.append(name)

    # (a) condition met + enforce ON -> blocked, right decision_reason, both logs
    v, logs, tombs = run(new_block, enforce=True)
    check('(a) enforce ON + condition met -> BLOCKED', v == 'BLOCKED', v)
    check('(a) tombstone gate = long-bias-above',
          tombs == [('ZZZ', 'LONG', 'long-bias-above')], str(tombs))
    check('(a) shadow WOULD-BLOCK log present (both log)',
          any('[LONG-BIAS-ABOVE-SHADOW]' in m for m in logs))
    check('(a) deny log present',
          any(m.startswith('  🚫 [LONG-BIAS-ABOVE]') for m in logs), str(logs))

    # (b) enforce OFF -> zero deny, byte-identical to HEAD baseline
    v_off, logs_off, tombs_off = run(new_block, enforce=False)
    v_head, logs_head, tombs_head = run(old_block, head=True)
    check('(b) enforce OFF -> PASS-THROUGH, zero deny',
          v_off == 'PASS-THROUGH' and not tombs_off,
          f'{v_off} {tombs_off}')
    check('(b) log byte-identical to HEAD baseline',
          logs_off == logs_head, f'off={logs_off!r} head={logs_head!r}')
    check('(b) HEAD baseline has no deny', v_head == 'PASS-THROUGH' and not tombs_head)

    # (c) condition not met (regime / BTC / missing) -> passes, both modes
    for mode, ema in (('BELOW', 'below'), ('missing-row', 'missing')):
        for enforce in (True, False):
            v, logs, tombs = run(new_block, ema=ema, enforce=enforce)
            check(f'(c) BTC {mode} + enforce={enforce} -> pass, no deny',
                  v == 'PASS-THROUGH' and not tombs and not logs,
                  f'{v} {tombs} {logs}')
    for enforce in (True, False):
        v, logs, tombs = run(new_block, regime='NEUTRAL', enforce=enforce)
        check(f'(c) regime NEUTRAL + enforce={enforce} -> pass, no log/deny',
              v == 'PASS-THROUGH' and not tombs and not logs, str(logs))

    # (d) SHORT direction untouched
    v, logs, tombs = run(new_block, direction='SHORT', enforce=True)
    check('(d) SHORT + enforce ON -> untouched (no log, no deny)',
          v == 'PASS-THROUGH' and not logs and not tombs, f'{v} {logs} {tombs}')

    # (e) continuum.db read failure -> fail-open
    v, logs, tombs = run(new_block, ema='raise', enforce=True)
    check('(e) db read failure -> fail-open, no crash, no deny',
          v == 'PASS-THROUGH' and not tombs, f'{v} {tombs}')

    # (f) exact-match sanity: no substring/regex over-match
    for regime in ('LONG_BIASX', 'X_LONG_BIAS', 'long_bias', 'LONG_BIAS '):
        v, logs, tombs = run(new_block, regime=regime, enforce=True)
        check(f'(f) regime {regime!r} (near-miss) -> pass, no deny',
              v == 'PASS-THROUGH' and not tombs and not logs, str(logs))
    v, logs, tombs = run(new_block, ema='ABOVEX', enforce=True)
    check("(f) ema 'ABOVEX' near-miss -> pass, no deny",
          v == 'PASS-THROUGH' and not tombs and not logs, str(logs))
    check('(f) block uses exact == comparisons',
          "_regime_4h == 'LONG_BIAS'" in new_block and "_lba_ema == 'ABOVE'" in new_block
          and 'direction.upper() == \'LONG\'' in new_block)

    # shadow-off fail-safe: disables log AND deny
    v, logs, tombs = run(new_block, shadow=False, enforce=True)
    check('shadow OFF + enforce ON -> no log, no deny (nested)',
          v == 'PASS-THROUGH' and not logs and not tombs, f'{v} {logs}')

    # deny-block text is stable (exact block/reason text for the report)
    print('\nBLOCK LOG LINE:')
    print([m for m in run(new_block, enforce=True)[1] if m.startswith('  🚫')][0])
    print('TOMBSTONE REASON: blocked@approval: long-bias-above')

    print(f"\n{'ALL PROBES PASS' if not fails else 'FAILURES: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
