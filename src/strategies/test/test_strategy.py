"""Barebones strategy: buy on Nth bar, hold M bars, sell. Repeats up to max_trades."""

import argparse
from typing import Optional

from nautilus_trader.model.data import Bar
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.events import OrderFilled
from nautilus_trader.model.events import PositionChanged
from nautilus_trader.model.events import PositionClosed
from nautilus_trader.model.events import PositionOpened
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.trading.strategy import Strategy
from nautilus_trader.trading.strategy import StrategyConfig

from src.common.instrument import resolve_instrument, resolve_price_type
from src.common.order_helpers import submit_market_order
from src.common.position_tracker import PositionTracker
from src.common.type_utils import call_bool_attr


class TestStrategyConfig(StrategyConfig):
    ticker: str
    volume: int
    buy_after_bars: int = 5
    hold_bars: int = 10
    max_trades: int = 1000
    venue: str = "NASDAQ"


class TestStrategy(Strategy):
    def __init__(self, config: TestStrategyConfig) -> None:
        super().__init__(config)
        self.ticker = config.ticker
        self.venue = config.venue
        self.volume = config.volume
        self.buy_after_bars = config.buy_after_bars
        self.hold_bars = config.hold_bars
        self.max_trades = config.max_trades

        self.instrument_id: Optional[InstrumentId] = None
        self.bar_type = None
        self._bar_count = 0
        self._bars_since_last_trade = 0
        self._bars_held = 0
        self._tracker: Optional[PositionTracker] = None

    def on_start(self) -> None:
        self.instrument_id = resolve_instrument(self.cache, self.ticker, self.venue)

        if self.instrument_id is None:
            self.log.error(f"Could not resolve instrument for ticker: {self.ticker}")
            return

        self._tracker = PositionTracker(self)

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
        self.log.info(
            f"Subscribing bars instrument={self.instrument_id} bar_type={self.bar_type} "
            f"price_type={bar_spec.price_type} "
            f"buy_after={self.buy_after_bars} hold={self.hold_bars} volume={self.volume} max_trades={self.max_trades}"
        )
        self.subscribe_bars(self.bar_type)
        self._tracker.sync("startup")

    def on_stop(self) -> None:
        for order in self.cache.orders():
            if call_bool_attr(order, "is_open"):
                self.cancel_order(order)

    def on_bar(self, bar: Bar) -> None:
        if not self.bar_type or self._tracker is None:
            self.log.warning("on_bar called before bar_type ready; skipping")
            return

        self._tracker.sync("bar")

        if bar.bar_type != self.bar_type:
            self.log.warning(
                f"on_bar bar_type mismatch (got {bar.bar_type}, subscribed {self.bar_type}); still processing bar"
            )

        self._bar_count += 1
        pos_qty = self._tracker.position_qty
        trades_done = self._tracker.trades_completed
        self.log.info(
            f"Bar #{self._bar_count} {bar.bar_type} O={bar.open} H={bar.high} L={bar.low} C={bar.close} | "
            f"pos={pos_qty} bars_since_trade={self._bars_since_last_trade} "
            f"bars_held={self._bars_held} trades_done={trades_done}"
        )

        if pos_qty > 0:
            if self._tracker.has_working_order(OrderSide.SELL):
                self.log.info("Exit order already working; waiting for position to update before submitting another SELL")
                return
            self._bars_held += 1
            if self._bars_held >= self.hold_bars:
                self.log.info(f"Hold threshold reached ({self.hold_bars} bars); submitting SELL qty={pos_qty}")
                submit_market_order(
                    self,
                    side=OrderSide.SELL,
                    quantity=pos_qty,
                    client_order_id=f"test_sell_{self._bar_count}",
                    reduce_only=True,
                )
        else:
            if trades_done < self.max_trades:
                if self._tracker.has_working_order(OrderSide.BUY):
                    self.log.info("Entry order already working; waiting for fill/position update before submitting another BUY")
                    return
                if self._tracker.has_working_order(OrderSide.SELL):
                    self.log.info("Sell order still working while flat in strategy state; waiting for live state reconciliation")
                    return
                self._bars_since_last_trade += 1
                if self._bars_since_last_trade >= self.buy_after_bars:
                    self.log.info(
                        f"Flat — bar threshold met ({self._bars_since_last_trade}/{self.buy_after_bars}); "
                        f"submitting BUY qty={self.volume}"
                    )
                    submit_market_order(
                        self,
                        side=OrderSide.BUY,
                        quantity=self.volume,
                        client_order_id=f"test_buy_{self._bar_count}",
                    )
                    self._bars_since_last_trade = 0

    # -- event hooks: sync live state on every lifecycle event -------------------

    def on_order_filled(self, event: OrderFilled) -> None:
        client_id = str(event.client_order_id) if event.client_order_id else ""
        last_qty = getattr(event, "last_qty", None) or getattr(event, "quantity", None)
        self.log.info(
            f"OrderFilled client_order_id={client_id} last_qty={last_qty} "
            f"instrument={getattr(event, 'instrument_id', None)}"
        )
        self._sync("order_filled")

    def on_order_submitted(self, event) -> None:
        self._sync("order_submitted")

    def on_order_accepted(self, event) -> None:
        self._sync("order_accepted")

    def on_order_updated(self, event) -> None:
        self._sync("order_updated")

    def on_order_canceled(self, event) -> None:
        self._sync("order_canceled")

    def on_order_rejected(self, event) -> None:
        self._sync("order_rejected")

    def on_position_opened(self, event: PositionOpened) -> None:
        self._bars_held = 0
        self._bars_since_last_trade = 0
        self._sync("position_opened")

    def on_position_changed(self, event: PositionChanged) -> None:
        self._sync("position_changed")

    def on_position_closed(self, event: PositionClosed) -> None:
        self._bars_held = 0
        self._bars_since_last_trade = 0
        self._sync("position_closed")

    def _sync(self, reason: str) -> None:
        if self._tracker is not None:
            self._tracker.sync(reason)

    # -- CLI integration ---------------------------------------------------------

    @classmethod
    def from_cli_args(cls, bars: list[Bar], args: argparse.Namespace) -> "TestStrategy":
        config = TestStrategyConfig(
            ticker=args.ticker,
            venue=getattr(args, "venue", "NASDAQ"),
            volume=args.volume,
            buy_after_bars=args.buy_after_bars,
            hold_bars=args.hold_bars,
            max_trades=args.max_trades,
        )
        return cls(config=config)


STRATEGY_CLASS = TestStrategy


def add_strategy_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--volume", type=int, default=100, help="Shares per trade (default: 100)")
    parser.add_argument(
        "--buy-after-bars",
        type=int,
        default=5,
        help="Submit BUY after this many bars (default: 5)",
    )
    parser.add_argument(
        "--hold-bars",
        type=int,
        default=10,
        help="Hold position for this many bars before SELL (default: 10)",
    )
    parser.add_argument(
        "--max-trades",
        type=int,
        default=1000,
        help="Maximum buy/sell cycles (default: 1000)",
    )
