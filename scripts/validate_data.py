"""
Validate data accuracy by comparing against external sources and checking data quality.
"""

import argparse
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
from nautilus_trader.model.data import BarSpecification, BarType
from nautilus_trader.model.enums import AggregationSource, BarAggregation, PriceType
from nautilus_trader.persistence.catalog import ParquetDataCatalog


def fetch_yahoo_finance_data(ticker: str, start_date: datetime, end_date: datetime) -> Optional[pd.DataFrame]:
    """
    Fetch historical data from Yahoo Finance (free, no API key needed).
    
    Note: This uses a simple web scraping approach. For production, consider using yfinance library.
    """
    try:
        import yfinance as yf
        
        # Download data
        stock = yf.Ticker(ticker)
        df = stock.history(start=start_date, end=end_date, interval="1m")
        
        if df.empty:
            return None
        
        # Reset index to get datetime as column
        df.reset_index(inplace=True)
        
        return df
    except ImportError:
        print("  Note: yfinance not installed. Install with: pip install yfinance")
        print("  Skipping Yahoo Finance comparison...")
        return None
    except Exception as e:
        print(f"  Warning: Could not fetch Yahoo Finance data: {e}")
        return None


def validate_data_quality(bars: list, ticker: str) -> dict:
    """
    Validate data quality by checking for common issues.
    
    Returns:
        Dictionary with validation results
    """
    if not bars:
        return {"error": "No bars to validate"}
    
    # Sort by timestamp
    bars.sort(key=lambda b: b.ts_event)
    
    issues = []
    warnings = []
    
    # Check 1: Missing bars during market hours
    # Market hours: 9:30 AM - 4:00 PM ET (14:30 - 21:00 UTC in winter, 13:30 - 20:00 UTC in summer)
    market_hours_bars = []
    for bar in bars:
        dt = datetime.fromtimestamp(bar.ts_event / 1e9)
        hour = dt.hour
        minute = dt.minute
        
        # Check if during market hours (9:30 AM - 4:00 PM ET)
        # Assuming UTC-5 (EST) or UTC-4 (EDT) - adjust as needed
        # For simplicity, checking 14:30-21:00 UTC (9:30 AM - 4:00 PM EST)
        if 14 <= hour < 21 or (hour == 13 and minute >= 30):
            market_hours_bars.append(bar)
    
    # Check for large gaps (more than 5 minutes between consecutive bars during market hours)
    if len(market_hours_bars) > 1:
        gaps = []
        for i in range(1, len(market_hours_bars)):
            gap_minutes = (market_hours_bars[i].ts_event - market_hours_bars[i-1].ts_event) / (60 * 1e9)
            if gap_minutes > 5:
                gaps.append({
                    "from": datetime.fromtimestamp(market_hours_bars[i-1].ts_event / 1e9),
                    "to": datetime.fromtimestamp(market_hours_bars[i].ts_event / 1e9),
                    "minutes": gap_minutes
                })
        
        if gaps:
            warnings.append(f"Found {len(gaps)} gaps > 5 minutes during market hours")
            if len(gaps) <= 5:
                for gap in gaps[:5]:
                    warnings.append(f"  Gap: {gap['from']} to {gap['to']} ({gap['minutes']:.1f} min)")
    
    # Check 2: Price movements are reasonable
    extreme_moves = []
    for i in range(1, len(bars)):
        prev_close = bars[i-1].close.as_double()
        curr_close = bars[i].close.as_double()
        
        if prev_close > 0:
            pct_change = abs((curr_close - prev_close) / prev_close) * 100
            # Flag moves > 10% in a single minute as suspicious
            if pct_change > 10:
                extreme_moves.append({
                    "timestamp": datetime.fromtimestamp(bars[i].ts_event / 1e9),
                    "from": prev_close,
                    "to": curr_close,
                    "pct_change": pct_change
                })
    
    if extreme_moves:
        issues.append(f"Found {len(extreme_moves)} extreme price moves (>10% in 1 minute)")
        for move in extreme_moves[:5]:
            issues.append(f"  {move['timestamp']}: ${move['from']:.2f} -> ${move['to']:.2f} ({move['pct_change']:.2f}%)")
    
    # Check 3: High/Low are consistent with Open/Close
    inconsistent_bars = []
    for bar in bars:
        open_px = bar.open.as_double()
        high_px = bar.high.as_double()
        low_px = bar.low.as_double()
        close_px = bar.close.as_double()
        
        if high_px < open_px or high_px < close_px:
            inconsistent_bars.append({
                "timestamp": datetime.fromtimestamp(bar.ts_event / 1e9),
                "issue": f"High ({high_px:.2f}) < Open ({open_px:.2f}) or Close ({close_px:.2f})"
            })
        if low_px > open_px or low_px > close_px:
            inconsistent_bars.append({
                "timestamp": datetime.fromtimestamp(bar.ts_event / 1e9),
                "issue": f"Low ({low_px:.2f}) > Open ({open_px:.2f}) or Close ({close_px:.2f})"
            })
    
    if inconsistent_bars:
        issues.append(f"Found {len(inconsistent_bars)} bars with inconsistent OHLC values")
        for issue in inconsistent_bars[:5]:
            issues.append(f"  {issue['timestamp']}: {issue['issue']}")
    
    # Check 4: Volume is reasonable (not all zeros, not suspiciously high)
    zero_volume_count = sum(1 for bar in bars if int(bar.volume) == 0)
    if zero_volume_count > len(bars) * 0.1:  # More than 10% zero volume
        warnings.append(f"High percentage of zero-volume bars: {zero_volume_count}/{len(bars)} ({zero_volume_count/len(bars)*100:.1f}%)")
    
    # Check 5: Timestamps are sequential
    out_of_order = []
    for i in range(1, len(bars)):
        if bars[i].ts_event < bars[i-1].ts_event:
            out_of_order.append({
                "index": i,
                "timestamp": datetime.fromtimestamp(bars[i].ts_event / 1e9)
            })
    
    if out_of_order:
        issues.append(f"Found {len(out_of_order)} bars with out-of-order timestamps")
    
    return {
        "total_bars": len(bars),
        "market_hours_bars": len(market_hours_bars),
        "issues": issues,
        "warnings": warnings,
        "price_range": {
            "min": min(b.close.as_double() for b in bars),
            "max": max(b.close.as_double() for b in bars),
            "avg": sum(b.close.as_double() for b in bars) / len(bars)
        }
    }


def compare_with_yahoo_finance(
    catalog_bars: list,
    ticker: str,
    start_date: datetime,
    end_date: datetime,
    sample_size: int = 20
) -> dict:
    """
    Compare catalog data with Yahoo Finance data.
    
    Returns:
        Dictionary with comparison results
    """
    # Sample bars for comparison
    sample_bars = catalog_bars[::max(1, len(catalog_bars) // sample_size)][:sample_size]
    
    yahoo_finance_data = fetch_yahoo_finance_data(ticker, start_date, end_date)

    if yahoo_finance_data is None or yahoo_finance_data.empty:
        return {"error": "Could not fetch Yahoo Finance data for comparison"}
    
    comparisons = []
    matches = 0
    close_matches = 0
    
    for bar in sample_bars:
        bar_dt = datetime.fromtimestamp(bar.ts_event / 1e9)
        # Make timezone-naive for comparison
        if bar_dt.tzinfo is not None:
            bar_dt = bar_dt.replace(tzinfo=None)
        
        yahoo_finance_bar = None
        min_time_diff = timedelta(minutes=10)

        for _, row in yahoo_finance_data.iterrows():
            yahoo_finance_datetime = row['Datetime'] if 'Datetime' in row else row.index
            if isinstance(yahoo_finance_datetime, pd.Timestamp):
                yahoo_finance_datetime = yahoo_finance_datetime.to_pydatetime()
            if yahoo_finance_datetime.tzinfo is not None:
                yahoo_finance_datetime = yahoo_finance_datetime.replace(tzinfo=None)

            time_diff = abs(bar_dt - yahoo_finance_datetime)
            if time_diff < min_time_diff:
                min_time_diff = time_diff
                yahoo_finance_bar = row

        if yahoo_finance_bar is None:
            continue
        
        catalog_close = bar.close.as_double()
        yahoo_finance_close = float(yahoo_finance_bar['Close'])

        diff_pct = abs((catalog_close - yahoo_finance_close) / yahoo_finance_close) * 100 if yahoo_finance_close > 0 else 0
        
        comparison = {
            "timestamp": bar_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "catalog_close": catalog_close,
            "yahoo_finance_close": yahoo_finance_close,
            "difference": catalog_close - yahoo_finance_close,
            "difference_pct": diff_pct
        }
        
        comparisons.append(comparison)
        
        if diff_pct < 0.01:  # Within 0.01%
            matches += 1
        elif diff_pct < 0.1:  # Within 0.1%
            close_matches += 1
    
    if not comparisons:
        return {"error": "No matching bars found for comparison"}
    
    avg_diff_pct = sum(c["difference_pct"] for c in comparisons) / len(comparisons)
    max_diff_pct = max(c["difference_pct"] for c in comparisons)
    
    return {
        "samples_compared": len(comparisons),
        "exact_matches": matches,
        "close_matches": close_matches,
        "average_difference_pct": avg_diff_pct,
        "max_difference_pct": max_diff_pct,
        "comparisons": comparisons[:10]  # Show first 10
    }


def main():
    parser = argparse.ArgumentParser(description="Validate data accuracy and quality")
    parser.add_argument(
        "--ticker",
        type=str,
        default="AAPL",
        help="Ticker symbol to validate (default: AAPL)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Number of recent days to validate (default: 7)",
    )
    parser.add_argument(
        "--catalog",
        type=str,
        default="./catalog",
        help="Path to catalog directory (default: ./catalog)",
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Compare with Yahoo Finance data (requires yfinance: pip install yfinance)",
    )
    
    args = parser.parse_args()
    
    catalog_path = Path(args.catalog)
    if not catalog_path.exists():
        print(f"Error: Catalog not found at {catalog_path.absolute()}")
        return
    
    catalog = ParquetDataCatalog(str(catalog_path))
    
    # Find instrument
    instruments = catalog.instruments()
    instrument = None
    for candidate in instruments:
        if candidate.id.symbol.value == args.ticker:
            instrument = candidate
            break
    
    if instrument is None:
        print(f"Error: Instrument {args.ticker} not found in catalog")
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
    
    # Load bars
    print(f"Loading bars for {args.ticker}...")
    all_bars = list(catalog.bars(bar_type=bar_type))
    
    if not all_bars:
        print(f"No bars found for {args.ticker}")
        return
    
    # Filter to recent days
    cutoff_date = datetime.now() - timedelta(days=args.days)
    cutoff_ts = int(cutoff_date.timestamp() * 1_000_000_000)
    recent_bars = [bar for bar in all_bars if bar.ts_event >= cutoff_ts]
    
    if not recent_bars:
        print(f"No bars found in last {args.days} days. Using most recent bars...")
        recent_bars = all_bars[-1000:]
    
    print(f"Validating {len(recent_bars)} bars...")
    
    # Validate data quality
    print(f"\n{'='*80}")
    print("Data Quality Validation")
    print(f"{'='*80}")
    
    quality_results = validate_data_quality(recent_bars, args.ticker)
    
    print(f"Total bars analyzed: {quality_results['total_bars']}")
    print(f"Market hours bars: {quality_results['market_hours_bars']}")
    print(f"\nPrice range: ${quality_results['price_range']['min']:.2f} - ${quality_results['price_range']['max']:.2f}")
    print(f"Average price: ${quality_results['price_range']['avg']:.2f}")
    
    if quality_results.get('issues'):
        print(f"\n[!] ISSUES FOUND ({len(quality_results['issues'])}):")
        for issue in quality_results['issues'][:10]:
            print(f"  - {issue}")
    else:
        print("\n[OK] No major issues found")
    
    if quality_results.get('warnings'):
        print(f"\n[WARNING] WARNINGS ({len(quality_results['warnings'])}):")
        for warning in quality_results['warnings'][:10]:
            print(f"  - {warning}")
    
    # Compare with Yahoo Finance if requested
    if args.compare:
        print(f"\n{'='*80}")
        print("Comparison with Yahoo Finance")
        print(f"{'='*80}")
        
        start_date = datetime.fromtimestamp(recent_bars[0].ts_event / 1e9)
        end_date = datetime.fromtimestamp(recent_bars[-1].ts_event / 1e9)
        
        comparison_results = compare_with_yahoo_finance(
            recent_bars, args.ticker, start_date, end_date
        )
        
        if "error" in comparison_results:
            print(f"  {comparison_results['error']}")
        else:
            print(f"Samples compared: {comparison_results['samples_compared']}")
            print(f"Exact matches (<0.01% diff): {comparison_results['exact_matches']}")
            print(f"Close matches (<0.1% diff): {comparison_results['close_matches']}")
            print(f"Average difference: {comparison_results['average_difference_pct']:.4f}%")
            print(f"Max difference: {comparison_results['max_difference_pct']:.4f}%")
            
            if comparison_results['average_difference_pct'] < 0.1:
                print("\n[OK] Data matches Yahoo Finance closely")
            elif comparison_results['average_difference_pct'] < 1.0:
                print("\n[WARNING] Data has minor differences from Yahoo Finance")
            else:
                print("\n[ERROR] Data has significant differences from Yahoo Finance")
            
            print("\nSample comparisons:")
            for comp in comparison_results['comparisons'][:5]:
                print(f"  {comp['timestamp']}: Catalog=${comp['catalog_close']:.2f}, "
                      f"YF=${comp['yahoo_finance_close']:.2f}, Diff={comp['difference']:.2f} ({comp['difference_pct']:.4f}%)")
    
    print(f"\n{'='*80}\n")


if __name__ == "__main__":
    main()
