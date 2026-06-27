.PHONY: setup sync patch-nautilus-ib load-data backtest chart polymarket-smoke all

# Canonical first-run / bootstrap command: installs deps and applies all
# third-party patches in patches/. Safe to re-run — every patch is idempotent.
setup: sync patch-nautilus-ib

# Plain dependency sync. Prefer `make setup` so patches are applied too.
sync:
	uv sync

patch-nautilus-ib:
	uv run patches/apply_all.py

load-data:
	uv run scripts/data_loader.py --tickers AAPL MSFT TSLA --days 30

backtest:
	uv run src/backtest/runner.py --strategy test.test_strategy

chart:
	uv run src/tools/candlestick_chart.py --ticker AAPL

polymarket-smoke:
	uv run src/live/polymarket_runner.py --strategy test.polymarket_smoke --mode data

all: load-data backtest
