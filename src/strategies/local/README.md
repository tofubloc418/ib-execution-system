# Local (private) strategies

Place strategy modules here. They are not committed to git (except this README and `__init__.py`).

Each module should follow the same contract as production modules under `src/strategies/*.py` or `test.test_strategy`: export `STRATEGY_CLASS`, `add_strategy_args`, and implement `from_cli_args` on the strategy class.

Example file `src/strategies/local/my_algo.py` is loaded with:

```bash
uv run src/backtest/runner.py --strategy local.my_algo --ticker AAPL
```

Use `src.common` for shared helpers (`instrument`, `order_helpers`, etc.).
