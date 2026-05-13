"""Backtest runner: dynamic strategy load, catalog data, NT results."""

import argparse
import importlib
import sys
from datetime import datetime
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from nautilus_trader.model.currencies import USD
from nautilus_trader.model.data import BarSpecification, BarType
from nautilus_trader.model.enums import AggregationSource, BarAggregation, PriceType
from nautilus_trader.model.objects import Money
from nautilus_trader.persistence.catalog import ParquetDataCatalog

from src.backtest.engine import run_backtest


def _parse_base_args() -> tuple[argparse.Namespace, argparse.ArgumentParser]:
    parser = argparse.ArgumentParser(
        description="Run backtest for any strategy (one engine, full data, NT results only)"
    )
    parser.add_argument(
        "--strategy",
        type=str,
        required=True,
        help="Module under src.strategies (top-level .py basename, or test.*, local.*)",
    )
    parser.add_argument("--ticker", type=str, default="AAPL", help="Ticker (default: AAPL)")
    parser.add_argument(
        "--catalog",
        type=str,
        default="./catalog",
        help="Catalog path (default: ./catalog)",
    )
    parser.add_argument(
        "--start-date",
        type=str,
        default=None,
        help="Start date (YYYY-MM-DD) to filter bars",
    )
    parser.add_argument(
        "--end-date",
        type=str,
        default=None,
        help="End date (YYYY-MM-DD) to filter bars",
    )
    parser.add_argument(
        "--starting-balance",
        type=float,
        default=1_000_000.0,
        help="Starting account balance in USD (default: 1000000)",
    )
    args, _ = parser.parse_known_args()
    return args, parser


def _load_bars_and_instrument(
    catalog: ParquetDataCatalog,
    ticker: str,
    start_date: str | None,
    end_date: str | None,
) -> tuple[list, object]:
    instruments = catalog.instruments()
    instrument = None
    for candidate in instruments:
        if candidate.id.symbol.value == ticker:
            instrument = candidate
            break

    if instrument is None:
        raise ValueError(f"Instrument {ticker} not found in catalog")

    bar_spec = BarSpecification(
        step=1,
        aggregation=BarAggregation.MINUTE,
        price_type=PriceType.LAST,
    )
    bar_type = BarType(
        instrument_id=instrument.id,
        bar_spec=bar_spec,
        aggregation_source=AggregationSource.EXTERNAL,
    )

    bars = list(catalog.bars(bar_type=bar_type))
    if not bars:
        raise ValueError(f"No bars found for {ticker}")
    bars = [b for b in bars if b.bar_type.instrument_id == instrument.id]
    if not bars:
        raise ValueError(f"No bars found for {ticker}")

    bars.sort(key=lambda b: b.ts_event)

    if start_date or end_date:
        start_ns = None
        end_ns = None
        if start_date:
            dt = datetime.strptime(start_date, "%Y-%m-%d")
            start_ns = int(dt.timestamp() * 1_000_000_000)
        if end_date:
            dt = datetime.strptime(end_date, "%Y-%m-%d")
            end_ns = int((dt.timestamp() + 86400) * 1_000_000_000)
        bars = [b for b in bars if (start_ns is None or b.ts_event >= start_ns) and (end_ns is None or b.ts_event <= end_ns)]
        if not bars:
            raise ValueError(f"No bars in date range {start_date or 'start'} to {end_date or 'end'}")

    return bars, instrument


def main() -> None:
    base_args, parser = _parse_base_args()

    try:
        module = importlib.import_module(f"src.strategies.{base_args.strategy}")
    except ModuleNotFoundError as e:
        print(f"Error: Strategy '{base_args.strategy}' not found. {e}", file=sys.stderr)
        sys.exit(1)

    if not hasattr(module, "add_strategy_args") or not hasattr(module, "STRATEGY_CLASS"):
        print(
            f"Error: Strategy module '{base_args.strategy}' must export add_strategy_args and STRATEGY_CLASS.",
            file=sys.stderr,
        )
        sys.exit(1)

    module.add_strategy_args(parser)
    args = parser.parse_args()

    catalog_path = Path(args.catalog)
    if not catalog_path.exists():
        print(
            f"Error: Catalog not found at {catalog_path.absolute()}. "
            "Please run 'make load-data' first.",
            file=sys.stderr,
        )
        sys.exit(1)

    catalog = ParquetDataCatalog(str(catalog_path))
    bars, instrument = _load_bars_and_instrument(
        catalog=catalog,
        ticker=args.ticker,
        start_date=args.start_date,
        end_date=args.end_date,
    )

    strategy_cls = module.STRATEGY_CLASS
    strategy = strategy_cls.from_cli_args(bars, args)

    starting_balance = Money(args.starting_balance, USD)
    results = run_backtest(
        instrument=instrument,
        strategy=strategy,
        bars=bars,
        starting_balance=starting_balance,
    )


if __name__ == "__main__":
    main()
