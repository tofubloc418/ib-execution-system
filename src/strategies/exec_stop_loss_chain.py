"""
ExecStopLossChain Strategy Implementation

This strategy executes a large order in multiple clips, with each subsequent clip
triggering only when the price improves by a specified amount from the previous clip.
Supports multiple independent cycles in a single backtest run.
"""

import argparse
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from nautilus_trader.model.data import Bar
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.enums import TimeInForce
from nautilus_trader.model.events import OrderFilled
from nautilus_trader.model.identifiers import ClientOrderId, InstrumentId
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.model.orders import MarketOrder
from nautilus_trader.trading.strategy import Strategy
from nautilus_trader.trading.strategy import StrategyConfig

from src.common.instrument import resolve_instrument, resolve_price_type
from src.common.type_utils import call_bool_attr


@dataclass
class CycleState:
    """State for one execution cycle."""

    starting_price: Optional[Price] = None
    clips_executed: int = 0
    fill_prices: list[Price] = field(default_factory=list)
    last_fill_ts: Optional[int] = None
    exit_ts: Optional[int] = None
    all_clips_entered: bool = False
    position_closed: bool = False
    filled_quantity: int = 0


class ExecStopLossChainConfig(StrategyConfig):
    """
    Configuration for ExecStopLossChain strategy.

    Attributes:
        ticker: Instrument symbol (e.g., 'AAPL')
        total_volume: Total shares/units to execute per cycle
        side: 'BUY' or 'SELL'
        number_of_clips: Number of execution clips per cycle
        price_improvements: Price improvement percentages for triggers
        cycle_start_times: List of cycle start timestamps (nanoseconds since epoch)
        max_execution_minutes: Max time (minutes) to execute all clips per cycle (default: 30)
        exit_minutes_after_last_fill: Exit X minutes after last filled clip (default: 10)
        venue: Trading venue (default: NASDAQ)
    """

    ticker: str
    total_volume: int
    side: str
    number_of_clips: int
    price_improvements: list[float]
    cycle_start_times: list[int]
    max_execution_minutes: int = 30
    exit_minutes_after_last_fill: int = 10
    venue: str = "NASDAQ"


class ExecStopLossChain(Strategy):
    """
    Execution strategy that breaks a large order into clips per cycle.

    Each clip executes only when the price improves by the specified percentage
    from the previous filled clip price. Supports multiple cycles in one run;
    each cycle has independent state and runs the same logic.
    """

    def __init__(self, config: ExecStopLossChainConfig) -> None:
        super().__init__(config)

        if len(config.price_improvements) < config.number_of_clips:
            raise ValueError(
                f"price_improvements length ({len(config.price_improvements)}) must be >= "
                f"number_of_clips ({config.number_of_clips})"
            )

        self.ticker = config.ticker
        self.venue = config.venue
        self.total_volume = config.total_volume
        self.side = config.side
        self.number_of_clips = config.number_of_clips
        self.price_improvements = config.price_improvements
        self.cycle_start_times = list(config.cycle_start_times)
        self.max_execution_minutes = config.max_execution_minutes
        self.exit_minutes_after_last_fill = config.exit_minutes_after_last_fill

        self.clip_size = self.total_volume // self.number_of_clips
        self.remainder = self.total_volume % self.number_of_clips

        self._cycles: dict[int, CycleState] = {}
        self._order_id_to_cycle_ts: dict[str, int] = {}

        self.instrument_id: Optional[InstrumentId] = None
        self.bar_type = None

    def on_start(self) -> None:
        self.instrument_id = resolve_instrument(self.cache, self.ticker, self.venue)

        if self.instrument_id is None:
            self.log.error(f"Could not resolve instrument for ticker: {self.ticker}")
            return

        from nautilus_trader.model.data import BarSpecification, BarType
        from nautilus_trader.model.enums import AggregationSource, BarAggregation, PriceType

        bar_spec = BarSpecification(
            step=1,
            aggregation=BarAggregation.MINUTE,
            price_type=resolve_price_type(PriceType, self.instrument_id, self.ticker),
        )
        self.bar_type = BarType(
            instrument_id=self.instrument_id,
            bar_spec=bar_spec,
            aggregation_source=AggregationSource.EXTERNAL,
        )
        self.subscribe_bars(self.bar_type)

        for cycle_start_ts in self.cycle_start_times:
            start_dt = datetime.fromtimestamp(cycle_start_ts / 1e9)
            self.clock.set_time_alert(f"cycle_start_{cycle_start_ts}", start_dt)
            timeout_ts = cycle_start_ts + self.max_execution_minutes * 60 * 1_000_000_000
            timeout_dt = datetime.fromtimestamp(timeout_ts / 1e9)
            self.clock.set_time_alert(f"timeout_{cycle_start_ts}", timeout_dt)

    def on_stop(self) -> None:
        for order in self.cache.orders():
            if call_bool_attr(order, "is_open"):
                self.cancel_order(order)

    def on_bar(self, bar: Bar) -> None:
        if not self.bar_type:
            return

        mid_price = Price(
            (bar.high.as_double() + bar.low.as_double()) / 2.0,
            precision=bar.close.precision,
        )

        for cycle_start_ts, state in list(self._cycles.items()):
            if state.position_closed or state.all_clips_entered:
                continue
            timeout_ts = cycle_start_ts + self.max_execution_minutes * 60 * 1_000_000_000
            if bar.ts_event >= timeout_ts:
                continue
            if self._should_trigger_next_clip(state, mid_price):
                self._execute_clip(cycle_start_ts, state.clips_executed, mid_price)

    def on_time_alert(self, event) -> None:
        name = event.name
        if name.startswith("cycle_start_"):
            cycle_start_ts = int(name.split("_")[-1])
            self._on_cycle_start(cycle_start_ts)
        elif name.startswith("timeout_"):
            cycle_start_ts = int(name.split("_")[-1])
            self._on_cycle_timeout(cycle_start_ts)
        elif name.startswith("exit_"):
            cycle_start_ts = int(name.split("_")[-1])
            self._on_cycle_exit(cycle_start_ts)

    def _on_cycle_start(self, cycle_start_ts: int) -> None:
        if cycle_start_ts in self._cycles:
            return
        state = CycleState()
        if self.bar_type:
            bars = self.cache.bars(self.bar_type)
            if bars:
                last_bar = bars[-1]
                state.starting_price = Price(
                    (last_bar.high.as_double() + last_bar.low.as_double()) / 2.0,
                    precision=last_bar.close.precision,
                )
        self._cycles[cycle_start_ts] = state

    def _on_cycle_timeout(self, cycle_start_ts: int) -> None:
        state = self._cycles.get(cycle_start_ts)
        if not state:
            return
        prefix = f"cycle_{cycle_start_ts}_"
        for order in self.cache.orders():
            if not call_bool_attr(order, "is_open"):
                continue
            client_order_id = str(order.client_order_id) if order.client_order_id else ""
            if client_order_id.startswith(prefix):
                self.cancel_order(order)
        state.all_clips_entered = True
        if state.clips_executed > 0 and not state.position_closed and state.last_fill_ts is not None:
            state.exit_ts = state.last_fill_ts + self.exit_minutes_after_last_fill * 60 * 1_000_000_000
            exit_dt = datetime.fromtimestamp(state.exit_ts / 1e9)
            self.clock.set_time_alert(f"exit_{cycle_start_ts}", exit_dt)

    def _on_cycle_exit(self, cycle_start_ts: int) -> None:
        state = self._cycles.get(cycle_start_ts)
        if not state or state.position_closed or state.filled_quantity <= 0:
            return
        self._close_cycle_position(cycle_start_ts)

    def on_order_filled(self, event: OrderFilled) -> None:
        order_id_str = str(event.order_id)
        cycle_start_ts = self._order_id_to_cycle_ts.get(order_id_str)
        if cycle_start_ts is None:
            order = self.cache.order(event.order_id)
            if order and order.client_order_id:
                client_order_id = str(order.client_order_id)
                if client_order_id.startswith("cycle_") and "_" in client_order_id.replace("cycle_", "", 1):
                    parts = client_order_id.split("_")
                    if len(parts) >= 2:
                        try:
                            cycle_start_ts = int(parts[1])
                        except ValueError:
                            pass
            if cycle_start_ts is None:
                return
            self._order_id_to_cycle_ts[order_id_str] = cycle_start_ts

        state = self._cycles.get(cycle_start_ts)
        if not state:
            return
        state.fill_prices.append(event.last_px)
        state.clips_executed += 1
        state.last_fill_ts = event.ts_event
        clip_volume = (self.clip_size + self.remainder) if state.clips_executed == self.number_of_clips else self.clip_size
        state.filled_quantity += clip_volume

        try:
            self.clock.cancel_time_alert(f"exit_{cycle_start_ts}")
        except Exception:
            pass
        state.exit_ts = state.last_fill_ts + self.exit_minutes_after_last_fill * 60 * 1_000_000_000
        exit_dt = datetime.fromtimestamp(state.exit_ts / 1e9)
        self.clock.set_time_alert(f"exit_{cycle_start_ts}", exit_dt)

    def _execute_clip(self, cycle_start_ts: int, clip_index: int, current_price: Price) -> None:
        state = self._cycles.get(cycle_start_ts)
        if not state or clip_index >= self.number_of_clips:
            return
        if clip_index == self.number_of_clips - 1:
            clip_volume = self.clip_size + self.remainder
        else:
            clip_volume = self.clip_size

        order_side = OrderSide.BUY if self.side.upper() == "BUY" else OrderSide.SELL
        client_order_id = ClientOrderId(f"cycle_{cycle_start_ts}_{clip_index}")

        order = MarketOrder(
            trader_id=self.trader_id,
            strategy_id=self.id,
            instrument_id=self.instrument_id,
            client_order_id=client_order_id,
            order_side=order_side,
            quantity=Quantity.from_int(clip_volume),
            time_in_force=TimeInForce.GTC,
            reduce_only=False,
            init_id=self.uuid_factory.generate(),
            ts_init=self.clock.timestamp_ns(),
        )
        self.submit_order(order)

        if clip_index == self.number_of_clips - 1:
            state.all_clips_entered = True

    def _should_trigger_next_clip(self, state: CycleState, current_price: Price) -> bool:
        if state.clips_executed >= self.number_of_clips:
            return False
        improvement = self.price_improvements[state.clips_executed]
        if state.clips_executed == 0:
            if state.starting_price is None:
                return False
            reference_price = state.starting_price.as_double()
        else:
            if not state.fill_prices:
                return False
            reference_price = state.fill_prices[-1].as_double()
        if self.side.upper() == "BUY":
            required_price = reference_price * (1.0 - improvement)
            return current_price.as_double() <= required_price
        else:
            required_price = reference_price * (1.0 + improvement)
            return current_price.as_double() >= required_price

    def _close_cycle_position(self, cycle_start_ts: int) -> None:
        state = self._cycles.get(cycle_start_ts)
        if not state or state.position_closed or state.filled_quantity <= 0:
            return
        close_side = OrderSide.SELL if self.side.upper() == "BUY" else OrderSide.BUY
        client_order_id = ClientOrderId(f"cycle_{cycle_start_ts}_close")
        close_order = MarketOrder(
            trader_id=self.trader_id,
            strategy_id=self.id,
            instrument_id=self.instrument_id,
            client_order_id=client_order_id,
            order_side=close_side,
            quantity=Quantity.from_int(state.filled_quantity),
            time_in_force=TimeInForce.GTC,
            reduce_only=True,
            init_id=self.uuid_factory.generate(),
            ts_init=self.clock.timestamp_ns(),
        )
        self.submit_order(close_order)
        state.position_closed = True

    @classmethod
    def from_cli_args(cls, bars: list["Bar"], args: argparse.Namespace) -> "ExecStopLossChain":
        """Build a configured strategy instance from CLI args and bar data."""
        price_improvements = args.price_improvements or [0.1, 0.15, 0.2, 0.25, 0.3]
        min_window_ns = (
            args.max_execution_minutes + args.exit_minutes_after_last_fill
        ) * 60 * 1_000_000_000
        interval_ns = args.iteration_interval * 60 * 1_000_000_000
        start_ts = bars[0].ts_event
        end_ts = bars[-1].ts_event
        current_ts = start_ts
        cycle_start_times: list[int] = []
        while current_ts + min_window_ns <= end_ts and len(cycle_start_times) < args.iterations:
            cycle_start_times.append(current_ts)
            current_ts += interval_ns
        config = ExecStopLossChainConfig(
            ticker=args.ticker,
            venue=getattr(args, "venue", "NASDAQ"),
            total_volume=args.volume,
            side=args.side,
            number_of_clips=args.clips,
            price_improvements=price_improvements,
            cycle_start_times=cycle_start_times,
            max_execution_minutes=args.max_execution_minutes,
            exit_minutes_after_last_fill=args.exit_minutes_after_last_fill,
        )
        return cls(config=config)


STRATEGY_CLASS = ExecStopLossChain


def add_strategy_args(parser: argparse.ArgumentParser) -> None:
    """Add strategy-specific CLI arguments to the parser."""
    parser.add_argument("--volume", type=int, default=1000, help="Total volume per cycle (default: 1000)")
    parser.add_argument("--side", type=str, choices=["BUY", "SELL"], default="BUY")
    parser.add_argument("--clips", type=int, default=5, help="Clips per cycle (default: 5)")
    parser.add_argument(
        "--price-improvements",
        type=float,
        nargs="+",
        default=None,
        help="Improvement %% (e.g. 0.1 0.15 0.2). Default: 0.1 0.15 0.2 0.25 0.3",
    )
    parser.add_argument(
        "--max-execution-minutes",
        type=int,
        default=30,
        help="Max minutes to execute all clips per cycle (default: 30)",
    )
    parser.add_argument(
        "--iteration-interval",
        type=int,
        default=5,
        help="Minutes between cycle start times (default: 5)",
    )
    parser.add_argument(
        "--exit-minutes-after-last-fill",
        type=int,
        default=10,
        help="Exit X minutes after last filled clip (default: 10)",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=1000,
        help="Max cycles (default: 1000)",
    )
