# Signal Research — 2026-12-21 19:26 UTC

## Hypotheses Tested

| Pattern | Tokens | Trades | WR | Avg PnL | Verdict |
|---------|--------|--------|-----|---------|--------|
| bollinger_squeeze | 20 | 923 | 70.9% | +0.7714% | ✅ PASS |
| volume_breakout | 20 | 303 | 0.0% | +0.0000% | ❌ FAIL |
| consecutive_3_candles | 20 | 146 | 0.0% | +0.0000% | ❌ FAIL |

## Candidates Generated

- `bollinger_squeeze_long_candidate.py` — bollinger_squeeze LONG (WR=64.7%, 453 trades)
- `bollinger_squeeze_short_candidate.py` — bollinger_squeeze SHORT (WR=76.8%, 470 trades)

## Next Steps

1. Review candidate files in `scripts/signals/_candidates/`
2. Implement real-time detection logic in `run_signal()`
3. Run paper trading for 48h before enabling
4. If profitable, move to `scripts/signals/` and register
