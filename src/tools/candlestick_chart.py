"""
Interactive candlestick chart for a ticker.

Loads bar data from the Parquet catalog and displays an interactive
candlestick chart with volume in the browser.
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from nautilus_trader.model.data import BarSpecification, BarType
from nautilus_trader.model.enums import AggregationSource, BarAggregation, PriceType
from nautilus_trader.persistence.catalog import ParquetDataCatalog


def _load_bars_and_instrument(
    catalog: ParquetDataCatalog,
    ticker: str,
    start_date: str | None,
    end_date: str | None,
) -> tuple[list, object]:
    """Load bars and instrument from catalog; filter by ticker and optional date range."""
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
        bars = [
            b
            for b in bars
            if (start_ns is None or b.ts_event >= start_ns)
            and (end_ns is None or b.ts_event <= end_ns)
        ]
        if not bars:
            raise ValueError(
                f"No bars in date range {start_date or 'start'} to {end_date or 'end'}"
            )

    return bars, instrument


def _bars_to_dataframe(bars: list) -> pd.DataFrame:
    """Convert NautilusTrader Bar objects to a pandas DataFrame."""
    rows = []
    for bar in bars:
        dt = datetime.fromtimestamp(bar.ts_event / 1e9)
        rows.append(
            {
                "datetime": dt,
                "open": float(bar.open.as_double()),
                "high": float(bar.high.as_double()),
                "low": float(bar.low.as_double()),
                "close": float(bar.close.as_double()),
                "volume": int(bar.volume.as_double()),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    """Main execution."""
    parser = argparse.ArgumentParser(
        description="Display interactive candlestick chart for a ticker"
    )
    parser.add_argument(
        "--ticker",
        type=str,
        default="AAPL",
        help="Ticker symbol (default: AAPL)",
    )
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
    try:
        bars, instrument = _load_bars_and_instrument(
            catalog=catalog,
            ticker=args.ticker,
            start_date=args.start_date,
            end_date=args.end_date,
        )
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    df = _bars_to_dataframe(bars)

    # Refined color palette (softer, professional)
    UP_COLOR = "#10b981"   # emerald-500
    DOWN_COLOR = "#f43f5e"  # rose-500
    BG_DARK = "#0f172a"    # slate-900
    BG_PLOT = "#1e293b"    # slate-800
    GRID_COLOR = "rgba(148, 163, 184, 0.15)"
    TEXT_COLOR = "#e2e8f0"

    # Create subplots: candlestick on top, volume on bottom
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.72, 0.28],
        subplot_titles=("", ""),
    )

    # Candlestick trace with thicker wicks and refined colors
    fig.add_trace(
        go.Candlestick(
            x=df["datetime"],
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name=args.ticker,
            increasing_line_color=UP_COLOR,
            decreasing_line_color=DOWN_COLOR,
            increasing_fillcolor=UP_COLOR,
            decreasing_fillcolor=DOWN_COLOR,
            line=dict(width=1.2),
        ),
        row=1,
        col=1,
    )

    # Volume bars: semi-transparent, spaced, matching candle colors
    vol_colors = [
        f"rgba(16, 185, 129, 0.6)" if c >= o else f"rgba(244, 63, 94, 0.6)"
        for o, c in zip(df["open"], df["close"])
    ]
    fig.add_trace(
        go.Bar(
            x=df["datetime"],
            y=df["volume"],
            marker_color=vol_colors,
            marker_line_width=0,
            showlegend=False,
        ),
        row=2,
        col=1,
    )

    # Custom dark theme layout
    fig.update_layout(
        title=dict(
            text=f"<b>{args.ticker}</b>",
            font=dict(size=22, color=TEXT_COLOR),
            x=0.02,
            xanchor="left",
        ),
        paper_bgcolor=BG_DARK,
        plot_bgcolor=BG_PLOT,
        font=dict(family="Inter, system-ui, sans-serif", color=TEXT_COLOR, size=12),
        margin=dict(t=60, b=50, l=60, r=60),
        height=720,
        xaxis2_rangeslider_visible=False,
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            bgcolor="rgba(0,0,0,0)",
        ),
    )

    # Price subplot: more ticks, subtle grid, price axis on right
    price_min = df["low"].min()
    price_max = df["high"].max()
    price_dtick = 0.5 if (price_max - price_min) < 20 else 1.0
    fig.update_yaxes(
        gridcolor=GRID_COLOR,
        zeroline=False,
        tickfont=dict(color=TEXT_COLOR, size=11),
        dtick=price_dtick,
        side="right",
        row=1,
        col=1,
    )
    # Time axis: tick every 30 minutes (1800000 ms)
    fig.update_xaxes(
        gridcolor=GRID_COLOR,
        zeroline=False,
        tickfont=dict(color=TEXT_COLOR, size=10),
        dtick=30 * 60 * 1000,
        tickformat="%b %d\n%H:%M",
        row=1,
        col=1,
    )

    # Volume subplot: more ticks, subtle grid
    fig.update_yaxes(
        gridcolor=GRID_COLOR,
        zeroline=False,
        tickfont=dict(color=TEXT_COLOR, size=10),
        row=2,
        col=1,
    )
    fig.update_xaxes(
        gridcolor=GRID_COLOR,
        zeroline=False,
        tickfont=dict(color=TEXT_COLOR, size=10),
        dtick=30 * 60 * 1000,
        tickformat="%b %d\n%H:%M",
        row=2,
        col=1,
    )

    # Range selector and rangeslider with styled buttons
    fig.update_xaxes(
        rangeslider_visible=True,
        rangeslider_thickness=0.06,
        rangeslider_bgcolor=BG_PLOT,
        rangeselector=dict(
            bgcolor=BG_PLOT,
            activecolor="#334155",
            bordercolor=GRID_COLOR,
            borderwidth=1,
            font=dict(color=TEXT_COLOR, size=11),
            buttons=[
                dict(count=1, label="1D", step="day", stepmode="todate"),
                dict(count=5, label="5D", step="day", stepmode="todate"),
                dict(count=1, label="1M", step="month", stepmode="todate"),
                dict(step="all", label="All"),
            ],
        ),
        rangebreaks=[dict(bounds=["sat", "mon"])],
        row=1,
        col=1,
    )
    fig.update_xaxes(
        rangebreaks=[dict(bounds=["sat", "mon"])],
        row=2,
        col=1,
    )

    # Add spacing between volume bars for clarity
    fig.update_layout(bargap=0.2)

    fig.show()


if __name__ == "__main__":
    main()
