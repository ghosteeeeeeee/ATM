#!/usr/bin/env python3
"""Regression: the long-midband tombstone must be src-scoped.

Bug (orchestrator 2026-12-17): `_tombstone_pending(..., 'long-midband')` was
called without `src_contains`, so its UPDATE stamped EVERY PENDING row for
token+direction. A sibling non-exempt block (grind-breakout-v2+, atr-trend+)
killed the exempt bb-squeeze+ rows — SUSHI 2026-12-12, USUAL 2026-12-17 both
show bb-squeeze+ inheriting `blocked@approval: long-midband`.

Run: python3 analysis/test_tombstone_src_scoping.py
"""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, '/root/.hermes/scripts')
import signal_compactor as sc

tmp = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
tmp.close()
sc.RUNTIME_DB = tmp.name

conn = sqlite3.connect(tmp.name)
conn.execute("""CREATE TABLE signals (
    id INTEGER PRIMARY KEY, token TEXT, direction TEXT, source TEXT,
    decision TEXT, decision_reason TEXT, executed INT, updated_at TEXT)""")
conn.execute("INSERT INTO signals (token,direction,source,decision,executed) "
             "VALUES ('USUAL','LONG','bb-squeeze+','PENDING',0)")
conn.execute("INSERT INTO signals (token,direction,source,decision,executed) "
             "VALUES ('USUAL','LONG','bb-squeeze+','PENDING',0)")
conn.execute("INSERT INTO signals (token,direction,source,decision,executed) "
             "VALUES ('USUAL','LONG','atr-trend+','PENDING',0)")
conn.execute("INSERT INTO signals (token,direction,source,decision,executed) "
             "VALUES ('USUAL','LONG','atr-trend+','PENDING',1)")  # executed row must stay untouched
conn.commit()
conn.close()

# the fixed call shape used at signal_compactor.py:5140
sc._tombstone_pending('USUAL', 'LONG', 'long-midband', False,
                      src_contains='atr-trend+')

conn = sqlite3.connect(tmp.name)
rows = conn.execute("SELECT source, executed, decision_reason FROM signals").fetchall()
conn.close()
os.unlink(tmp.name)

squeeze = [r for r in rows if r[0] == 'bb-squeeze+']
blocked = [r for r in rows if r[0] == 'atr-trend+' and r[1] == 0]
execed = [r for r in rows if r[0] == 'atr-trend+' and r[1] == 1]

assert len(squeeze) == 2 and all(r[2] is None for r in squeeze), \
    f"exempt bb-squeeze+ rows must be untouched: {squeeze}"
assert len(blocked) == 1 and blocked[0][2] == 'blocked@approval: long-midband', \
    f"blocked same-source row must be stamped: {blocked}"
assert len(execed) == 1 and execed[0][2] is None, \
    f"executed row must stay untouched: {execed}"

# call-site guard: the wiring in signal_compactor.py must stay src-scoped
# (this test alone would pass if line ~5140 were reverted to unscoped)
_src = open('/root/.hermes/scripts/signal_compactor.py').read()
assert "src_contains=src or None" in _src, \
    "long-midband tombstone call site lost src scoping"
for _gate in ('pump-chain-long-high', 'pump-chain-rsi-min-long',
              'pump-chain-rsi-max-long', 'pump-chain-vel'):
    _i = _src.index(f"'{_gate}'")
    # the tombstone call line(s) for this gate must carry src_contains
    _seg = _src[_i:_src.index('continue', _i)]
    assert 'src_contains' in _seg, f"{_gate} tombstone lost src scoping"

# stale_10min-lie class (orchestrator 2026-12-18): approval-loop gates must
# tombstone with the true cause instead of leaving rows to die 'compaction_stale_10min'.
# Row stays PENDING (retry semantics unchanged) — tombstone is cause-label only.
# short-continuum is a token-level gate: tombstone correctly UNSCOPED (no src_contains).
for _gate in ('bb-bounce-short-flat', 'volbreak-high', 'coil-spring-regime',
              'pump-chain-vel-short', 'pump-chain-rise1m-short',
              'short-continuum'):
    _i = _src.index(f"'{_gate}'")
    # the _tombstone_pending(...) call containing this gate string must exist
    assert _src.rfind('_tombstone_pending', max(0, _i - 200), _i) != -1, \
        f"{_gate} block site lost its tombstone"
# source-scoped gates must keep src_contains (sibling-leak class, 2026-12-17)
for _gate in ('bb-bounce-short-flat', 'volbreak-high', 'coil-spring-regime',
              'pump-chain-vel-short', 'pump-chain-rise1m-short'):
    _i = _src.index(f"'{_gate}'")
    _seg = _src[_i:_src.index('continue', _i)]
    assert 'src_contains' in _seg, f"{_gate} tombstone lost src scoping"

# stale_10min-lie class, batch 2 (orchestrator 2026-12-19): accel-300 regime
# blocks (Step 2) + VEL-FILTER/VOL-FLOOR/SL-ZONE/HOTSET-FILTER family (Step 11).
# All src-scoped (combo source in scope at every site; slope-filter precedent).
_BATCH2 = ('directional-block', 'solana-only', 'delisted',
           'accel300-v3-short-extreme', 'accel300-v3-short-flat',
           'accel300-v3-long-extreme', 'accel300-v3-long-flat',
           'accel300-short-flat', 'accel300-short-recovery',
           'vel-filter-short', 'vol-floor', 'sl-zone',
           'source-blacklist', 'disabled-component', 'oc-only',
           'open-position', 'token-evicted', 'token-wr')
for _gate in _BATCH2:
    _i = _src.index(f"'{_gate}'")
    assert _src.rfind('_tombstone_pending', max(0, _i - 250), _i) != -1, \
        f"{_gate} block site lost its tombstone"
    _seg = _src[_i:_src.index('continue', _i)]
    assert 'src_contains' in _seg, f"{_gate} tombstone lost src scoping"
print("PASS: long-midband + pump-chain tombstones src-scoped; siblings untouched")
print("PASS: stale_10min-lie class (5 sites) tombstoned + src-scoped")
print("PASS: stale_10min-lie batch 2 (18 sites, accel-300 + Step 11 families) src-scoped")
