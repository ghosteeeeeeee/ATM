# Signal Research — 2026-12-30 19:26 UTC

## Hypotheses Tested

| Pattern | Tokens | Trades | WR | Avg PnL | Verdict |
|---------|--------|--------|-----|---------|--------|
| bollinger_squeeze | 20 | 1039 | 70.8% | +0.7721% | ✅ PASS |
| volume_breakout | 20 | 269 | 0.0% | +0.0000% | ❌ FAIL |
| consecutive_3_candles | 20 | 130 | 0.0% | +0.0000% | ❌ FAIL |

## Candidates Generated

- `bollinger_squeeze_long_candidate.py` — bollinger_squeeze LONG (WR=67.9%, 520 trades)
- `bollinger_squeeze_short_candidate.py` — bollinger_squeeze SHORT (WR=73.8%, 519 trades)

## Next Steps

1. Review candidate files in `scripts/signals/_candidates/`
2. Implement real-time detection logic in `run_signal()`
3. Run paper trading for 48h before enabling
4. If profitable, move to `scripts/signals/` and register
