"""
View recent data from the catalog.
"""

import argparse
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from nautilus_trader.model.data import BarSpecification, BarType
from nautilus_trader.model.enums import AggregationSource, BarAggregation, PriceType
from nautilus_trader.persistence.catalog import ParquetDataCatalog


def view_recent_data(
    ticker: str = "AAPL",
    days: int = 7,
    catalog_path: str = "./catalog",
    limit: int = 100,
):
    """
    View recent data from the catalog.
    
    Args:
        ticker: Ticker symbol to view
        days: Number of days to look back (default: 7)
        catalog_path: Path to catalog directory
        limit: Maximum number of bars to display
    """
    catalog = ParquetDataCatalog(str(catalog_path))
    
    # Find instrument
    instruments = catalog.instruments()
    instrument = None
    for candidate in instruments:
        if candidate.id.symbol.value == ticker:
            instrument = candidate
            break
    
    if instrument is None:
        print(f"Error: Instrument {ticker} not found in catalog")
        print(f"Available instruments: {[candidate.id.symbol.value for candidate in instruments]}")
        return
    
    # Get bar type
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
    
    # Load all bars
    print(f"Loading bars for {ticker}...")
    all_bars = list(catalog.bars(bar_type=bar_type))
    
    if not all_bars:
        print(f"No bars found for {ticker}")
        return
    
    # Sort by timestamp
    all_bars.sort(key=lambda bar: bar.ts_event)
    
    # Calculate cutoff date (days ago)
    cutoff_date = datetime.now() - timedelta(days=days)
    cutoff_ts = int(cutoff_date.timestamp() * 1_000_000_000)
    
    # Filter to recent bars
    recent_bars = [bar for bar in all_bars if bar.ts_event >= cutoff_ts]
    
    if not recent_bars:
        # If no bars in last N days, show the most recent bars
        print(f"No bars found in last {days} days. Showing most recent bars instead:")
        recent_bars = all_bars[-limit:]
    else:
        # Limit to most recent N bars
        recent_bars = recent_bars[-limit:]
    
    print(f"\n{'='*80}")
    print(f"Recent Data for {ticker} (Last {days} days)")
    print(f"{'='*80}")
    print(f"Total bars in catalog: {len(all_bars)}")
    print(f"Bars in last {days} days: {len([bar for bar in all_bars if bar.ts_event >= cutoff_ts])}")
    print(f"Showing: {len(recent_bars)} bars")
    
    if recent_bars:
        earliest = datetime.fromtimestamp(recent_bars[0].ts_event / 1e9)
        latest = datetime.fromtimestamp(recent_bars[-1].ts_event / 1e9)
        print(f"Date range: {earliest.strftime('%Y-%m-%d %H:%M:%S')} to {latest.strftime('%Y-%m-%d %H:%M:%S')}")
    
    print(f"{'='*80}\n")
    
    # Convert to DataFrame for display
    data = []
    for bar in recent_bars:
        dt = datetime.fromtimestamp(bar.ts_event / 1e9)
        data.append({
            "Timestamp": dt.strftime("%Y-%m-%d %H:%M:%S"),
            "Open": f"${bar.open.as_double():.2f}",
            "High": f"${bar.high.as_double():.2f}",
            "Low": f"${bar.low.as_double():.2f}",
            "Close": f"${bar.close.as_double():.2f}",
            "Volume": f"{int(bar.volume):,}",
        })
    
    df = pd.DataFrame(data)
    
    pd.set_option('display.max_rows', None)
    pd.set_option('display.width', None)
    pd.set_option('display.max_columns', None)
    print(df.to_string(index=False))
    
    # Summary statistics
    if recent_bars:
        print(f"\n{'='*80}")
        print("Summary Statistics")
        print(f"{'='*80}")
        closes = [bar.close.as_double() for bar in recent_bars]
        volumes = [int(bar.volume) for bar in recent_bars]
        
        print(f"Price Range: ${min(closes):.2f} - ${max(closes):.2f}")
        print(f"Average Close: ${sum(closes) / len(closes):.2f}")
        print(f"Total Volume: {sum(volumes):,}")
        print(f"Average Volume: {sum(volumes) / len(volumes):,.0f}")
        print(f"{'='*80}\n")


def main():
    parser = argparse.ArgumentParser(description="View recent data from catalog")
    parser.add_argument(
        "--ticker",
        type=str,
        default="AAPL",
        help="Ticker symbol to view (default: AAPL)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Number of days to look back (default: 7)",
    )
    parser.add_argument(
        "--catalog",
        type=str,
        default="./catalog",
        help="Path to catalog directory (default: ./catalog)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="Maximum number of bars to display (default: 100)",
    )
    
    args = parser.parse_args()
    
    catalog_path = Path(args.catalog)
    if not catalog_path.exists():
        print(f"Error: Catalog not found at {catalog_path.absolute()}")
        return
    
    view_recent_data(
        ticker=args.ticker,
        days=args.days,
        catalog_path=str(catalog_path),
        limit=args.limit,
    )


if __name__ == "__main__":
    main()
