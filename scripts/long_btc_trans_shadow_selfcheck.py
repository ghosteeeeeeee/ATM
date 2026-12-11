#!/usr/bin/env python3
"""Self-check for the LONG-BTC-TRANS-SHADOW log-only branch (brain_auditor #367).

Fails if the branch stops being zero-behavior (a deny sneaks in), if the flag
disappears, or if the regime predicate no longer means |momentum| > 0.6.
Run: python3 scripts/long_btc_trans_shadow_selfcheck.py
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HERE = os.path.dirname(os.path.abspath(__file__))
COMPACTOR = os.path.join(HERE, 'signal_compactor.py')
MARKER = 'LONG in BTC-TRANSITIONING SHADOW'
END_MARKER = '# ── EXTREME/FLAT regime blocks'


def branch_source() -> str:
    src = open(COMPACTOR).read()
    i = src.index(MARKER)
    j = src.index(END_MARKER, i)
    return src[i:j]


def main() -> int:
    from hermes_constants import LONG_BTC_TRANSITIONING_SHADOW as flag
    assert isinstance(flag, bool), 'flag must be a bool (revert is documented as set False)'

    # regime predicate still means |momentum| > 0.6
    from continuum_context import _classify_regime as cr
    assert cr(50.0, 'NEUTRAL', 0.61) == 'TRANSITIONING', 'fast momentum must classify TRANSITIONING'
    assert cr(50.0, 'NEUTRAL', 0.60) != 'TRANSITIONING', 'boundary is exclusive (>0.6)'
    assert cr(50.0, 'NEUTRAL', -0.70) == 'TRANSITIONING', 'fast DOWN momentum also TRANSITIONING'
    assert cr(80.0, 'BULL', 0.10) == 'BULL_TREND', 'slow bull must not be TRANSITIONING'

    b = branch_source()
    assert 'LONG_BTC_TRANSITIONING_SHADOW' in b, 'branch does not read the flag'
    assert 'log(' in b, 'branch does not log a WOULD-BLOCK line'
    assert 'LONG-BTC-TRANS-SHADOW' in b, 'log tag missing (census/join cannot find it)'
    assert 'except Exception' in b, 'branch is not fail-open'
    # contract: ZERO behavior. Any control-flow or penalty mutation in the branch
    # means it stopped being log-only.
    for pat, why in (
        (r'\bcontinue\b', 'continue'),
        (r'\breturn\b', 'return'),
        (r'_d4_gate_mult', 'penalty multiplier mutation'),
        (r'PENALTY_MULT', 'penalty constant use'),
        (r'\bdel\b', 'delete'),
        (r'execute\(', 'DB write'),
    ):
        assert not re.search(pat, b), f'DENY SNEAKED IN ({why}) — shadow must be log-only'
    assert re.search(r'if _lbt:', b), 'flag guard missing'
    assert 'get_btc_trend_context' in b, 'regime source missing'
    assert 'from hermes_constants import LONG_BTC_TRANSITIONING_SHADOW' in b, \
        'flag-off kill switch import site missing'
    assert "_lbt_ctx.get('regime') == 'TRANSITIONING'" in b, 'regime comparison missing'

    print('PASS: LONG-BTC-TRANS-SHADOW is log-only, fail-open, flag-guarded, '
          'regime predicate unchanged')
    return 0


if __name__ == '__main__':
    sys.exit(main())
