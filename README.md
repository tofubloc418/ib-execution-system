# nt-trading-system

Modular trading and backtesting on [NautilusTrader](https://nautilustrader.io/). Requires Python 3.11 or newer.

## Quick start

```bash
make setup
```

Installs dependencies with `uv` and applies vendor patches under `patches/`. Load sample data and run a backtest:

```bash
make load-data
make backtest
```

Live Interactive Brokers paper trading needs Docker and extra dependencies: `uv sync --extra live` (see documentation).

## Documentation

All guides are under [docs/](docs/) with a table of contents in [docs/readme.md](docs/readme.md).

## Project layout

- `src/backtest/` — backtest engine and runner
- `src/live/` — live paper runner (IB)
- `src/strategies/*.py` — production strategy modules (one module per `.py` at package root)
- `src/strategies/test/` — smoke-test strategies only (`test.test_strategy`)
- `src/strategies/local/` — your private strategies (gitignored except README / `__init__.py`)
- `src/common/` — shared helpers (instrument resolution, orders, position tracking)
- `scripts/` — data loader, validation, utilities
- `patches/` — idempotent fixes for installed `nautilus-trader` IB adapter code
