# How to run

## First-time setup

From the repository root:

```bash
make setup
```

This runs `uv sync` and `uv run patches/apply_all.py`. Live IB work also needs `uv sync --extra live` (see [docker_ib_setup.md](docker_ib_setup.md)).

## Historical data

```bash
uv run scripts/data_loader.py --tickers AAPL MSFT TSLA --days 30
```

Or: `make load-data` (same tickers and window as in the `Makefile`).

## Backtests

All strategies use one runner and one engine over the full bar range. Reports are NautilusTrader’s built-in fills, positions, orders, and portfolio stats.

```bash
uv run src/backtest/runner.py --strategy STRATEGY_NAME [options]
```

### Common arguments

Defined in `src/backtest/runner.py`:

- `--strategy` (required) — module under `src.strategies` (top-level `.py` name, or `test.*`, or `local.*`)
- `--ticker` — symbol (default `AAPL`)
- `--catalog` — Parquet catalog directory (default `./catalog`)
- `--start-date` / `--end-date` — `YYYY-MM-DD` filters on bar timestamps
- `--starting-balance` — USD float (default `1000000`)

Each strategy adds its own flags via `add_strategy_args` in its module. See [strategies/readme.md](strategies/readme.md) for `test.*` vs `local.*` layout.

### Makefile

- `make backtest` — runs `src/backtest/runner.py` with `--strategy test.test_strategy`
- `make all` — `make load-data` then `make backtest`
- `make chart` — `src/tools/candlestick_chart.py` with default ticker

For custom strategy parameters, call `uv run src/backtest/runner.py` directly.

## Live paper trading

```bash
uv sync --extra live
uv run src/live/runner.py --strategy test.test_strategy --ticker AAPL
```

Standalone gateway, futures, and FX examples: [docker_ib_setup.md](docker_ib_setup.md) and the module docstring in `src/live/runner.py`.

## Data quality

See [data_validation.md](data_validation.md).
