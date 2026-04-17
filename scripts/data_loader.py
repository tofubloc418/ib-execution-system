"""
Data loader for downloading historical bar data from Massive API
and registering it into NautilusTrader's Parquet catalog.
"""

import argparse
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional, Tuple

import requests
from dotenv import load_dotenv
from nautilus_trader.model.data import Bar
from nautilus_trader.model.data import BarSpecification
from nautilus_trader.model.data import BarType
from nautilus_trader.model.enums import AggregationSource
from nautilus_trader.model.enums import BarAggregation
from nautilus_trader.model.enums import PriceType
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.identifiers import Symbol
from nautilus_trader.model.identifiers import Venue
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.instruments import Equity
from nautilus_trader.model.objects import Price
from nautilus_trader.model.objects import Quantity
from nautilus_trader.persistence.catalog import ParquetDataCatalog

# Load environment variables
load_dotenv()

# Massive API base URL
MASSIVE_API_BASE = "https://api.polygon.io"

# Rate limiting: 5 calls per minute for free tier
# Minimum time between requests: 60 seconds / 5 calls = 12 seconds
MIN_REQUEST_INTERVAL = 12.0  # seconds between requests


class RateLimiter:
    """
    Efficient rate limiter that tracks request timing and handles 429 errors.
    """
    
    def __init__(self, min_interval: float = MIN_REQUEST_INTERVAL):
        """
        Initialize rate limiter.
        
        Args:
            min_interval: Minimum seconds between requests
        """
        self.min_interval = min_interval
        self.last_request_time: Optional[float] = None
        self.retry_count = 0
        self.max_retries = 5
    
    def wait_if_needed(self) -> None:
        """
        Wait if necessary to maintain rate limit.
        Uses actual elapsed time since last request for efficiency.
        """
        if self.last_request_time is None:
            # First request, no need to wait
            self.last_request_time = time.time()
            return
        
        elapsed = time.time() - self.last_request_time
        if elapsed < self.min_interval:
            wait_time = self.min_interval - elapsed
            time.sleep(wait_time)
        
        self.last_request_time = time.time()
    
    def handle_rate_limit_error(self, response: Optional[requests.Response] = None) -> bool:
        """
        Handle 429 rate limit errors with exponential backoff.
        
        Args:
            response: HTTP response object (if available)
            
        Returns:
            True if should retry, False if max retries exceeded
        """
        if response and response.status_code == 429:
            self.retry_count += 1
            
            if self.retry_count > self.max_retries:
                print(f"  Error: Max retries ({self.max_retries}) exceeded for rate limit")
                return False
            
            # Exponential backoff: 2^retry_count * base_delay
            backoff_time = (2 ** self.retry_count) * self.min_interval
            print(f"  Rate limit exceeded (429). Waiting {backoff_time:.1f}s before retry {self.retry_count}/{self.max_retries}...")
            time.sleep(backoff_time)
            self.last_request_time = time.time()
            return True
        
        # Reset retry count on successful request
        self.retry_count = 0
        return False


# Global rate limiter instance
_rate_limiter = RateLimiter()

# Mapping from Massive exchange codes to NautilusTrader venue names
MASSIVE_TO_VENUE = {
    "XNAS": "NASDAQ",      # NASDAQ Stock Market
    "XNYS": "NYSE",        # New York Stock Exchange
    "XASE": "AMEX",         # NYSE American (formerly AMEX)
    "BATS": "BATS",         # BATS Exchange
    "IEXG": "IEX",         # Investors Exchange
    "ARCA": "ARCA",        # NYSE Arca
    "EDGX": "EDGX",        # CBOE EDGX
    "EDGA": "EDGA",        # CBOE EDGA
    "XCHI": "CHX",         # Chicago Stock Exchange
    "XCIS": "CBOE",        # CBOE Stock Exchange
    "XNMS": "NASDAQ",      # NASDAQ Market System (use NASDAQ)
    "XNCM": "NASDAQ",      # NASDAQ Capital Market (use NASDAQ)
    "XNGS": "NASDAQ",      # NASDAQ Global Select (use NASDAQ)
    "XNMQ": "NASDAQ",      # NASDAQ Market (use NASDAQ)
    "OTC": "OTC",          # Over-the-counter
    "PINK": "PINK",        # Pink Sheets
    "GREY": "GREY",        # Grey Market
}


def get_ticker_details(ticker: str, api_key: str, rate_limiter: RateLimiter) -> dict[str, Any]:
    """
    Get ticker details from Massive API to determine the primary exchange/venue.
    
    Args:
        ticker: Stock ticker symbol (e.g., 'AAPL')
        api_key: Massive API key
        rate_limiter: RateLimiter instance for API call throttling
        
    Returns:
        Dictionary with ticker details including primary_exchange
    """
    url = f"{MASSIVE_API_BASE}/v3/reference/tickers/{ticker}"
    
    params = {
        "apiKey": api_key,
    }
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            # Rate limit before request
            rate_limiter.wait_if_needed()
            
            response = requests.get(url, params=params)
            
            # Handle 429 rate limit errors
            if response.status_code == 429:
                if rate_limiter.handle_rate_limit_error(response):
                    continue  # Retry after backoff
                else:
                    return {}  # Max retries exceeded
            
            response.raise_for_status()
            
            data = response.json()
            
            if data.get("status") != "OK":
                print(f"  Warning: API returned status {data.get('status')}")
                return {}
            
            results = data.get("results", {})
            return results
            
        except requests.exceptions.RequestException as e:
            if attempt < max_retries - 1:
                wait_time = (2 ** attempt) * rate_limiter.min_interval
                print(f"  Warning: Request failed, retrying in {wait_time:.1f}s... ({e})")
                time.sleep(wait_time)
            else:
                print(f"  Warning: Could not fetch ticker details after {max_retries} attempts: {e}")
                return {}
    
    return {}


def detect_venue_from_ticker(ticker: str, api_key: str, rate_limiter: RateLimiter) -> str:
    """
    Detect the venue/exchange for a ticker by querying Massive API.
    
    Args:
        ticker: Stock ticker symbol
        api_key: Massive API key
        rate_limiter: RateLimiter instance for API call throttling
        
    Returns:
        Venue name (defaults to 'NASDAQ' if detection fails)
    """
    print(f"  Detecting venue for {ticker}...")
    
    details = get_ticker_details(ticker, api_key, rate_limiter)
    
    if not details:
        print(f"  Could not fetch ticker details, defaulting to NASDAQ")
        return "NASDAQ"
    
    primary_exchange = details.get("primary_exchange")
    
    if not primary_exchange:
        print(f"  No primary_exchange found in API response, defaulting to NASDAQ")
        return "NASDAQ"
    
    # Map Massive exchange code to NautilusTrader venue
    venue = MASSIVE_TO_VENUE.get(primary_exchange)
    
    if venue:
        print(f"  Detected venue: {venue} (from Massive exchange: {primary_exchange})")
        return venue
    else:
        print(f"  Unknown exchange code '{primary_exchange}', defaulting to NASDAQ")
        print(f"  Available exchange codes: {list(MASSIVE_TO_VENUE.keys())}")
        return "NASDAQ"


def download_bars_from_massive(
    ticker: str,
    start_date: str,
    end_date: str,
    api_key: str,
    rate_limiter: RateLimiter,
) -> list[dict[str, Any]]:
    """
    Download historical bar data from Massive API.
    
    Args:
        ticker: Stock ticker symbol (e.g., 'AAPL')
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format
        api_key: Massive API key
        rate_limiter: RateLimiter instance for API call throttling
        
    Returns:
        List of bar dictionaries with OHLCV data
    """
    url = f"{MASSIVE_API_BASE}/v2/aggs/ticker/{ticker}/range/1/minute/{start_date}/{end_date}"
    
    params = {
        "adjusted": "true",
        "sort": "asc",
        "limit": 50000,  # Max limit per request
        "apiKey": api_key,
    }
    
    all_bars = []
    next_url = url
    max_retries = 3
    
    print(f"Downloading bars for {ticker} from {start_date} to {end_date}...")
    
    while next_url:
        retry_count = 0
        success = False
        
        while retry_count < max_retries and not success:
            try:
                # Rate limit before request
                rate_limiter.wait_if_needed()
                
                response = requests.get(next_url, params=params if next_url == url else None)
                
                # Handle 429 rate limit errors
                if response.status_code == 429:
                    if rate_limiter.handle_rate_limit_error(response):
                        retry_count += 1
                        continue  # Retry after backoff
                    else:
                        print(f"  Error: Max retries exceeded for rate limit")
                        return all_bars
                
                response.raise_for_status()
                
                data = response.json()
                
                # Check status - DELAYED is acceptable, but log it
                status = data.get("status")
                if status not in ["OK", "DELAYED"]:
                    print(f"Error: API returned status {status}")
                    if "error" in data:
                        print(f"  Error message: {data.get('error')}")
                    return all_bars
                
                if status == "DELAYED":
                    print(f"  Note: Data is delayed (this is normal for recent market data)")
                
                results = data.get("results", [])
                if not results:
                    print(f"  No results returned for this request")
                    return all_bars
                
                all_bars.extend(results)
                print(f"  Downloaded {len(results)} bars (total: {len(all_bars)})")
                
                # Check for pagination
                next_url = data.get("next_url")
                if next_url:
                    # Add API key to next_url
                    next_url = f"{next_url}&apiKey={api_key}"
                    print("  Paginating...")
                
                success = True
                
            except requests.exceptions.RequestException as e:
                retry_count += 1
                if retry_count < max_retries:
                    wait_time = (2 ** retry_count) * rate_limiter.min_interval
                    print(f"  Request failed, retrying in {wait_time:.1f}s... ({e})")
                    time.sleep(wait_time)
                else:
                    print(f"Error downloading data after {max_retries} attempts: {e}")
                    return all_bars
        
        if not success:
            break
    
    print(f"Total bars downloaded: {len(all_bars)}")
    return all_bars


def create_instrument(ticker: str, api_key: str, rate_limiter: RateLimiter) -> Equity:
    """
    Create an Equity instrument for the given ticker.
    
    Args:
        ticker: Stock ticker symbol
        api_key: Massive API key (for venue detection)
        rate_limiter: RateLimiter instance for API call throttling
        
    Returns:
        Equity instrument object
    """
    venue_name = detect_venue_from_ticker(ticker, api_key, rate_limiter)
    venue = Venue(venue_name)
    symbol = Symbol(ticker)
    instrument_id = InstrumentId(symbol=symbol, venue=venue)

    return Equity(
        instrument_id=instrument_id,
        raw_symbol=symbol,
        currency=USD,
        price_precision=2,
        price_increment=Price.from_str("0.01"),
        lot_size=Quantity.from_int(1),
        ts_event=0,
        ts_init=0,
    )


def convert_to_nautilus_bars(
    raw_bars: list[dict[str, Any]],
    instrument: Equity,
) -> list[Bar]:
    """
    Convert raw Massive API bar data to NautilusTrader Bar objects.
    
    Args:
        raw_bars: List of bar dictionaries from Massive API
        instrument: Equity instrument object
        
    Returns:
        List of NautilusTrader Bar objects
    """
    bars = []
    
    # Create bar specification: 1 minute bars using LAST price
    bar_spec = BarSpecification(
        step=1,
        aggregation=BarAggregation.MINUTE,
        price_type=PriceType.LAST,
    )
    
    # Create bar type: external aggregation (bars come from API)
    bar_type = BarType(
        instrument_id=instrument.id,
        bar_spec=bar_spec,
        aggregation_source=AggregationSource.EXTERNAL,
    )
    
    for raw_bar in raw_bars:
        # Extract OHLCV data
        open_price = raw_bar.get("o")  # Open
        high_price = raw_bar.get("h")  # High
        low_price = raw_bar.get("l")   # Low
        close_price = raw_bar.get("c")  # Close
        volume = raw_bar.get("v", 0)   # Volume
        timestamp_ms = raw_bar.get("t")  # Timestamp in milliseconds
        
        if not all([open_price, high_price, low_price, close_price]):
            continue
        
        # Convert timestamp from milliseconds to nanoseconds
        ts_event = int(timestamp_ms * 1_000_000)
        ts_init = ts_event  # Use same timestamp for initialization
        
        # Create Price and Quantity objects
        open_px = Price(open_price, precision=instrument.price_precision)
        high_px = Price(high_price, precision=instrument.price_precision)
        low_px = Price(low_price, precision=instrument.price_precision)
        close_px = Price(close_price, precision=instrument.price_precision)
        vol_qty = Quantity(int(volume), precision=0)
        
        # Create Bar object
        bar = Bar(
            bar_type=bar_type,
            open=open_px,
            high=high_px,
            low=low_px,
            close=close_px,
            volume=vol_qty,
            ts_event=ts_event,
            ts_init=ts_init,
        )
        
        bars.append(bar)
    
    return bars


def get_existing_date_range(
    catalog: ParquetDataCatalog,
    ticker: str,
) -> Optional[Tuple[datetime, datetime]]:
    """
    Check what date range already exists in the catalog for a given ticker.
    
    Args:
        catalog: ParquetDataCatalog instance
        ticker: Ticker symbol to check
        
    Returns:
        Tuple of (earliest_date, latest_date) if data exists, None otherwise
    """
    try:
        # Find instrument
        instruments = catalog.instruments()
        instrument = None
        for candidate in instruments:
            if candidate.id.symbol.value == ticker:
                instrument = candidate
                break
        
        if instrument is None:
            return None
        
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
        
        # Query existing bars
        existing_bars = list(catalog.bars(bar_type=bar_type))
        
        if not existing_bars:
            return None
        
        # Find date range
        timestamps = [bar.ts_event for bar in existing_bars]
        earliest_ts = min(timestamps)
        latest_ts = max(timestamps)
        
        earliest_date = datetime.fromtimestamp(earliest_ts / 1e9)
        latest_date = datetime.fromtimestamp(latest_ts / 1e9)
        
        return (earliest_date, latest_date)
    except Exception as e:
        print(f"  Warning: Could not check existing data: {e}")
        return None


def calculate_download_ranges(
    requested_start: datetime,
    requested_end: datetime,
    existing_range: Optional[Tuple[datetime, datetime]],
) -> list[Tuple[datetime, datetime]]:
    """
    Calculate which date ranges need to be downloaded.
    
    Args:
        requested_start: Requested start date
        requested_end: Requested end date
        existing_range: Existing date range in catalog (earliest, latest) or None
        
    Returns:
        List of (start, end) tuples for ranges that need to be downloaded
    """
    if existing_range is None:
        # No existing data, download entire range
        return [(requested_start, requested_end)]
    
    existing_start, existing_end = existing_range
    ranges_to_download = []
    
    # Check if we need data before existing range
    if requested_start < existing_start:
        # Download from requested_start to min(existing_start, requested_end)
        end_date = min(existing_start - timedelta(days=1), requested_end)
        ranges_to_download.append((requested_start, end_date))
    
    # Check if we need data after existing range
    if requested_end > existing_end:
        # Download from max(existing_end + 1 day, requested_start) to requested_end
        start_date = max(existing_end + timedelta(days=1), requested_start)
        ranges_to_download.append((start_date, requested_end))
    
    # If no gaps, return empty list (all data exists)
    if not ranges_to_download:
        return []
    
    return ranges_to_download


def main():
    """Main execution flow for data loading."""
    parser = argparse.ArgumentParser(
        description="Download historical bar data from Massive API and store in NautilusTrader catalog"
    )
    parser.add_argument(
        "--tickers",
        type=str,
        nargs="+",
        default=["AAPL", "MSFT", "TSLA"],
        help="Ticker symbols to download (default: AAPL MSFT TSLA)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="Number of days to look back from today (default: 30)",
    )
    parser.add_argument(
        "--start-date",
        type=str,
        default=None,
        help="Start date in YYYY-MM-DD format (overrides --days if provided)",
    )
    parser.add_argument(
        "--end-date",
        type=str,
        default=None,
        help="End date in YYYY-MM-DD format (default: today)",
    )
    parser.add_argument(
        "--catalog",
        type=str,
        default="./catalog",
        help="Path to catalog directory (default: ./catalog)",
    )
    
    args = parser.parse_args()
    
    # Get API key from environment
    api_key = os.getenv("MASSIVE_API_KEY")
    if not api_key:
        raise ValueError("MASSIVE_API_KEY not found in environment variables. Please set it in .env file.")
    
    # Parse date range
    if args.end_date:
        end_date = datetime.strptime(args.end_date, "%Y-%m-%d")
    else:
        end_date = datetime.now()
    
    if args.start_date:
        start_date = datetime.strptime(args.start_date, "%Y-%m-%d")
    else:
        start_date = end_date - timedelta(days=args.days)
    
    if start_date > end_date:
        raise ValueError("Start date must be before end date")
    
    # Initialize catalog
    catalog_path = Path(args.catalog)
    catalog_path.mkdir(exist_ok=True)
    catalog = ParquetDataCatalog(str(catalog_path))
    
    # Initialize rate limiter for efficient API call management
    rate_limiter = RateLimiter()
    
    total_new_bars = 0
    total_existing_bars = 0
    
    # Process each ticker
    for ticker in args.tickers:
        print(f"\n{'='*60}")
        print(f"Processing {ticker}")
        print(f"{'='*60}")
        
        # Check existing data
        existing_range = get_existing_date_range(catalog, ticker)
        if existing_range:
            print(f"  Existing data: {existing_range[0].strftime('%Y-%m-%d')} to {existing_range[1].strftime('%Y-%m-%d')}")
        else:
            print(f"  No existing data found")
        
        # Calculate what needs to be downloaded
        ranges_to_download = calculate_download_ranges(start_date, end_date, existing_range)
        
        if not ranges_to_download:
            print(f"  All requested data already exists in catalog. Skipping download.")
            # Count existing bars for summary
            if existing_range:
                bar_spec = BarSpecification(
                    step=1,
                    aggregation=BarAggregation.MINUTE,
                    price_type=PriceType.LAST,
                )
                instrument = create_instrument(ticker, api_key, rate_limiter)
                bar_type = BarType(
                    instrument_id=instrument.id,
                    bar_spec=bar_spec,
                    aggregation_source=AggregationSource.EXTERNAL,
                )
                existing_bars = list(catalog.bars(bar_type=bar_type))
                total_existing_bars += len(existing_bars)
            continue
        
        print(f"  Downloading {len(ranges_to_download)} date range(s)...")
        
        # Download and process each range
        all_new_bars = []
        for range_start, range_end in ranges_to_download:
            start_date_str = range_start.strftime("%Y-%m-%d")
            end_date_str = range_end.strftime("%Y-%m-%d")
            print(f"    Range: {start_date_str} to {end_date_str}")
            
            # Download bars
            raw_bars = download_bars_from_massive(
                ticker=ticker,
                start_date=start_date_str,
                end_date=end_date_str,
                api_key=api_key,
                rate_limiter=rate_limiter,
            )
            
            if not raw_bars:
                print(f"    No data downloaded for this range, skipping...")
                continue
            
            all_new_bars.extend(raw_bars)
            
            # Rate limiting handled automatically by rate_limiter
        
        if not all_new_bars:
            print(f"  No new data downloaded for {ticker}, skipping...")
            continue
        
        # Create instrument (with venue detection)
        instrument = create_instrument(ticker, api_key, rate_limiter)
        
        # Convert to NautilusTrader format
        print(f"  Converting {len(all_new_bars)} new bars to NautilusTrader format...")
        new_bars = convert_to_nautilus_bars(all_new_bars, instrument)
        
        # Load existing bars if they exist
        existing_bars_list = []
        existing_timestamps = set()
        if existing_range:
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
            existing_bars_list = list(catalog.bars(bar_type=bar_type))
            # Create set of existing timestamps for fast lookup
            existing_timestamps = {bar.ts_event for bar in existing_bars_list}
            print(f"  Found {len(existing_bars_list)} existing bars in catalog")
        
        # Filter out any new bars that already exist (to avoid overlap errors)
        bars_to_write = [bar for bar in new_bars if bar.ts_event not in existing_timestamps]
        filtered_count = len(new_bars) - len(bars_to_write)
        
        if filtered_count > 0:
            print(f"  Filtered out {filtered_count} overlapping bars (already exist in catalog)")
        
        if not bars_to_write:
            print(f"  No new bars to write (all bars already exist in catalog)")
            continue
        
        # Sort by ts_event and split into contiguous segments.
        # NautilusTrader catalog requires disjoint intervals; writing multiple ranges
        # in one call creates a single file spanning all data, overlapping existing files.
        bars_to_write.sort(key=lambda b: b.ts_event)
        gap_threshold_ns = 2 * 24 * 60 * 60 * 1_000_000_000  # 2 days
        segments: list[list[Bar]] = []
        current_segment: list[Bar] = [bars_to_write[0]]
        for i in range(1, len(bars_to_write)):
            gap = bars_to_write[i].ts_event - bars_to_write[i - 1].ts_event
            if gap > gap_threshold_ns:
                segments.append(current_segment)
                current_segment = [bars_to_write[i]]
            else:
                current_segment.append(bars_to_write[i])
        segments.append(current_segment)
        
        # Count existing bars for summary
        existing_bars_count = len(existing_bars_list) if existing_range else 0
        
        # Write instrument once, then each segment separately
        print(f"  Writing instrument and {len(bars_to_write)} new bars in {len(segments)} segment(s)...")
        catalog.write_data([instrument])
        for segment in segments:
            catalog.write_data(segment)
        
        total_new_bars += len(bars_to_write)
        total_after = existing_bars_count + len(bars_to_write)
        print(f"  [OK] {ticker}: {len(bars_to_write)} new bars added (~{total_after} total bars in catalog)")
        
        # Rate limiting between tickers handled automatically by rate_limiter
    
    # Print summary
    print(f"\n{'='*60}")
    print("Data Loading Summary")
    print(f"{'='*60}")
    print(f"Tickers processed: {len(args.tickers)}")
    print(f"Date range requested: {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}")
    print(f"New bars downloaded: {total_new_bars}")
    print(f"Existing bars in catalog: {total_existing_bars}")
    print(f"Catalog path: {catalog_path.absolute()}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
