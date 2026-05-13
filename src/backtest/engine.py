"""Backtest engine: one engine, one strategy, NT built-in reports."""

import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from nautilus_trader.backtest.config import BacktestEngineConfig
from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.model import Money, TraderId, Venue
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.enums import AccountType, OmsType
from nautilus_trader.model.instruments import Instrument
from nautilus_trader.trading.strategy import Strategy

if TYPE_CHECKING:
    from nautilus_trader.model.data import Bar


def _create_engine() -> BacktestEngine:
    engine_config = BacktestEngineConfig(
        trader_id=TraderId("BACKTESTER-001"),
    )
    engine = BacktestEngine(config=engine_config)
    engine.add_venue(
        venue=Venue("SIM"),
        oms_type=OmsType.NETTING,
        account_type=AccountType.CASH,
        base_currency=None,
        starting_balances=[Money(1_000_000.0, USD)],
    )
    return engine


def _add_venue(
    engine: BacktestEngine,
    instrument: Instrument,
    starting_balance: Money,
) -> None:
    instrument_venue = instrument.id.venue
    if instrument_venue.value != "SIM":
        engine.add_venue(
            venue=instrument_venue,
            oms_type=OmsType.NETTING,
            account_type=AccountType.CASH,
            base_currency=None,
            starting_balances=[starting_balance],
        )


def _extract_results(engine: BacktestEngine) -> dict[str, Any]:
    fills_report = engine.trader.generate_fills_report()
    positions_report = engine.trader.generate_positions_report()
    orders_report = engine.trader.generate_orders_report()

    stats_pnls = {}
    stats_returns = {}
    stats_general = {}
    try:
        stats_pnls = engine.portfolio.analyzer.get_performance_stats_pnls()
    except Exception:
        pass
    try:
        stats_returns = engine.portfolio.analyzer.get_performance_stats_returns()
    except Exception:
        pass
    try:
        stats_general = engine.portfolio.analyzer.get_performance_stats_general()
    except Exception:
        pass

    return {
        "fills_report": fills_report,
        "positions_report": positions_report,
        "orders_report": orders_report,
        "stats_pnls": stats_pnls,
        "stats_returns": stats_returns,
        "stats_general": stats_general,
    }


def run_backtest(
    instrument: Instrument,
    strategy: Strategy,
    bars: list["Bar"],
    starting_balance: Money | None = None,
) -> dict[str, Any]:
    if starting_balance is None:
        starting_balance = Money(1_000_000.0, USD)

    engine = _create_engine()
    _add_venue(engine, instrument, starting_balance)
    engine.add_instrument(instrument)
    engine.add_strategy(strategy)
    engine.add_data(bars, sort=True)
    engine.run()
    results = _extract_results(engine)
    engine.dispose()
    return results
