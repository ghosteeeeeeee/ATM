# Signal Research — 2026-12-26 07:26 UTC

## Hypotheses Tested

| Pattern | Tokens | Trades | WR | Avg PnL | Verdict |
|---------|--------|--------|-----|---------|--------|
| bollinger_squeeze | 20 | 977 | 71.1% | +0.7778% | ✅ PASS |
| volume_breakout | 20 | 279 | 0.0% | +0.0000% | ❌ FAIL |
| consecutive_3_candles | 20 | 140 | 0.0% | +0.0000% | ❌ FAIL |

## Candidates Generated

- `bollinger_squeeze_long_candidate.py` — bollinger_squeeze LONG (WR=66.5%, 487 trades)
- `bollinger_squeeze_short_candidate.py` — bollinger_squeeze SHORT (WR=75.7%, 490 trades)

## Next Steps

1. Review candidate files in `scripts/signals/_candidates/`
2. Implement real-time detection logic in `run_signal()`
3. Run paper trading for 48h before enabling
4. If profitable, move to `scripts/signals/` and register
