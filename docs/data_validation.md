# Data validation

`scripts/validate_data.py` checks minute bars in the Parquet catalog for internal consistency and, optionally, compares closes to Yahoo Finance via `yfinance` (listed in `pyproject.toml`).

## Commands

```bash
uv run scripts/validate_data.py --ticker AAPL --days 7
uv run scripts/validate_data.py --ticker AAPL --days 7 --compare
uv run scripts/validate_data.py --ticker MSFT --catalog ./catalog --days 30
```

Flags: `--ticker`, `--days` (recent window), `--catalog` (default `./catalog`), `--compare` (Yahoo sample comparison).

## What gets checked

- Bars sorted by time; large gaps during a rough US cash-session window (heuristic in `scripts/validate_data.py`)
- OHLC consistency (high/low vs open/close)
- Very large one-bar moves (flagged as issues)
- Zero-volume bar share (warnings)
- With `--compare`: sampled catalog closes vs Yahoo minute history; prints average and max percent difference

## Interpreting output

The script prints plain-text tags such as `[OK]`, `[WARNING]`, `[!] ISSUES FOUND`, and `[ERROR]` for Yahoo comparison. Warnings often include missing minutes during the heuristic “market hours” filter; treat those as hints, not definitive session quality.

## If something fails

- **No bars** — load data first (`make load-data` or `scripts/data_loader.py`). Confirm ticker exists in the catalog (`scripts/view_data.py`).
- **Yahoo errors** — minute data may be missing for some dates; try a longer `--days` window or older range.
- **yfinance ImportError** — run `uv sync` so the locked environment includes `yfinance`.
