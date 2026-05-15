# Documentation

## Setup and operations

| Document | Purpose |
|----------|---------|
| [prediction_markets/README.md](prediction_markets/README.md) | Polymarket/Kalshi integration notes, NautilusTrader scope, and [simple Polymarket live setup](prediction_markets/polymarket/simple_trading_implementation.md) |
| [how_to_run.md](how_to_run.md) | Install, load data, backtests, Makefile targets |
| [data_validation.md](data_validation.md) | Checking catalog Parquet quality with `scripts/validate_data.py` |
| [docker_ib_setup.md](docker_ib_setup.md) | IB Gateway in Docker, live paper trading, ports, troubleshooting |
| [nautilus_ib_connection_patch.md](nautilus_ib_connection_patch.md) | Vendor patches under `patches/` for Nautilus IB adapter bugs |

## Strategies

| Document | Purpose |
|----------|---------|
| [strategies/readme.md](strategies/readme.md) | Strategy layout, doc folders (`test/` gitignored, `local/` private) |
| [strategies/local/README.md](strategies/local/README.md) | Private strategy docs (`local/*.md` gitignored except this file) |

## Source of truth

- CLI entry points: `src/backtest/runner.py`, `src/live/runner.py`
- Production strategies (committed): top-level `.py` modules under `src/strategies/` (next to `__init__.py`)
- Smoke tests: `src/strategies/test/` (companion docs: `docs/strategies/test/`, gitignored)
- Private strategies (gitignored): `src/strategies/local/` (docs: `docs/strategies/local/*`, gitignored except `README.md`)
- Shared helpers: `src/common/`
- Patches: `patches/apply_all.py` (run via `make setup` or `make patch-nautilus-ib`)
