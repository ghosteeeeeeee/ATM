#!/usr/bin/env python3
"""The sibling-gate structural check (the round-2 audit's demanded guard).

py_compile and AST cannot catch a gate embedded inside a docstring — a
string literal is valid syntax AND a valid first statement. The round-2
audit proved exactly that failure mode (close_position's choke-point gate
was inert string prose). This test asserts the gate is executable bytecode
and that both affected docstrings survived their edits.
"""
import importlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', 'scripts'))
import hyperliquid_exchange as H
importlib.reload(H)


def main():
    # the gate must be real bytecode (the audit's own check)
    names = H.close_position.__code__.co_names
    assert 'psycopg2' in names, (
        'close_position: the sibling gate is NOT executable (it landed in '
        'the docstring again — py_compile cannot catch this class)')
    # the docstrings must stay prose (help()/introspection)
    doc = H.close_position.__doc__ or ''
    assert 'psycopg2' not in doc, 'close_position: the gate leaked into the docstring'
    assert H.mirror_close.__doc__ and 'Close a real Hyperliquid' in (
        H.mirror_close.__doc__), 'mirror_close.__doc__ was demoted again'
    # the deferred contract must be reachable from mirror_close
    import inspect
    src = inspect.getsource(H.mirror_close)
    assert 'deferred' in src, 'mirror_close lost the deferred passthrough'
    # the same-direction helper's fail path must DENY the exemption
    dr_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               '..', 'scripts', 'decider_run.py')).read()
    i = dr_src.index('def _same_direction_open')
    seg = dr_src[i:i+1200]
    j = seg.index('except Exception:')
    assert 'return False' in seg[j:j+200], (
        '_same_direction_open: the DB-error path must fail CLOSED '
        '(return False = no exemption)')
    print('HL close gate: PASS — the sibling gate is executable bytecode, '
          'the docstrings clean, the deferred passthrough present, '
          'the same-direction fail path closed')


if __name__ == '__main__':
    main()
