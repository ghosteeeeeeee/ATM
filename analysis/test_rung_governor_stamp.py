#!/usr/bin/env python3
"""Rung-fill governor stamp round-trip — drives the REAL
_execute_pending_order_impl with every external seam patched:

  the open-position query → flat · the RIP gate → pass · the S1 gate →
  pass · the E1 confirm → OFF (legacy fill) · the cached A/B variant →
  v_test_arm · subprocess.run → CAPTURED (brain never runs).

Asserts: the exec succeeds, the state lands 'fired', and the captured
cmd carries BOTH stamps — --experiment rung_fill_governor:v_test_arm
(the position_manager close → ab_results loop closer) and
--exp-metadata-json (the _exp_metadata provenance) — plus --prearmed.

analysis/test_rung_governor_stamp.py — the A/B wiring unit③/④ check.
"""
import json, os, shutil, sys, tempfile, subprocess

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import paths
import hermes_constants as HC
import hermes_ab_utils as AB
import trade_watchdog as TW

TMP = tempfile.mkdtemp(prefix='governor-stamp-')
ORIG = {
    'paths.HERMES_DATA': paths.HERMES_DATA,
    'tw.HERMES_DATA': getattr(TW, 'HERMES_DATA', None),
    'tw.PENDING_ORDERS_STATE': TW.PENDING_ORDERS_STATE,
    'tw._PENDING_STATE_LOCK': TW._PENDING_STATE_LOCK,
    'tw._rip_climax_defer': TW._rip_climax_defer,
    'tw._s1_gate': TW._s1_gate,
    'tw._sixty_min_extreme': TW._sixty_min_extreme,
    'hc.MOMENTUM_CONFIRM_ENABLED': HC.MOMENTUM_CONFIRM_ENABLED,
    'ab.get_cached_ab_variant': AB.get_cached_ab_variant,
    'subprocess.run': subprocess.run,
}

ORDER = {
    'id': 'btc-auto-ladder-stamp-test', 'coin': 'BTC', 'direction': 'long',
    'trigger': 'above', 'trigger_price': 47000, 'amount_usdt': 11.1,
    'leverage': 10, 'sl': 46500, 'target': 48000, 'confidence': 60,
    'serial': False, 'entry_style': 'continuation',
}


def main():
    captured = {}

    def fake_run(cmd, **kw):
        captured['cmd'] = list(cmd)
        class R:
            returncode = 0
            stdout = '✓ Added trade #999999'
            stderr = ''
        return R()

    try:
        paths.HERMES_DATA = TMP
        TW.HERMES_DATA = TMP
        _st = os.path.join(TMP, 'pending_orders_state.json')
        TW.PENDING_ORDERS_STATE = _st
        TW._PENDING_STATE_LOCK = _st + '.lock'
        json.dump({}, open(_st, 'w'))
        TW._rip_climax_defer = lambda *a, **k: (False, '')
        TW._s1_gate = lambda order: None
        TW._sixty_min_extreme = lambda token: (47400.0, 47760.0)
        HC.MOMENTUM_CONFIRM_ENABLED = False          # E1 off → legacy fill
        AB.get_cached_ab_variant = lambda t, d: {'id': 'v_test_arm',
                                                 'params': {}}
        subprocess.run = fake_run

        # the CONTRACT: the monitor's gate site sets _ab_arm on the order
        # dict at emit (the deciding arm); this test covers the exec half
        # (the cmd carries it) — the monitor line is bug_hunter-reviewed.
        order = dict(ORDER)
        order['_ab_arm'] = 'v_test_arm'

        res = TW._execute_pending_order_impl(order)
        assert isinstance(res, dict), res
        assert res.get('hl_result') == 'success', res

        cmd = captured.get('cmd')
        assert cmd, 'subprocess.run never called — no exec attempted'
        assert '--experiment' in cmd, f'no --experiment flag: {cmd}'
        i = cmd.index('--experiment')
        assert cmd[i + 1] == 'rung_fill_governor:v_test_arm', cmd[i:i + 2]
        assert '--exp-metadata-json' in cmd, f'no exp-metadata flag: {cmd}'
        j = cmd.index('--exp-metadata-json')
        meta = json.loads(cmd[j + 1])
        assert meta == {'rung_fill_governor': 'v_test_arm'}, meta
        assert '--prearmed' in cmd, cmd
        assert '--target' in cmd and '--sl' in cmd, cmd

        st = json.load(open(_st))
        assert st.get('btc-auto-ladder-stamp-test', {}).get('status') == 'fired', st

        print('governor stamp round-trip: PASS — the cmd carries '
              '--experiment rung_fill_governor:v_test_arm + the '
              '_exp_metadata stamp; the state lands fired')
    finally:
        paths.HERMES_DATA = ORIG['paths.HERMES_DATA']
        TW.HERMES_DATA = ORIG['tw.HERMES_DATA']
        TW.PENDING_ORDERS_STATE = ORIG['tw.PENDING_ORDERS_STATE']
        TW._PENDING_STATE_LOCK = ORIG['tw._PENDING_STATE_LOCK']
        TW._rip_climax_defer = ORIG['tw._rip_climax_defer']
        TW._s1_gate = ORIG['tw._s1_gate']
        TW._sixty_min_extreme = ORIG['tw._sixty_min_extreme']
        HC.MOMENTUM_CONFIRM_ENABLED = ORIG['hc.MOMENTUM_CONFIRM_ENABLED']
        AB.get_cached_ab_variant = ORIG['ab.get_cached_ab_variant']
        subprocess.run = ORIG['subprocess.run']
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == '__main__':
    main()
