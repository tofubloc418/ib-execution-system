"""Polymarket smoke strategy: data-only, post-only limit, or quote-notional market buy."""

from __future__ import annotations

import argparse
from decimal import Decimal
from typing import Optional

from nautilus_trader.model.data import QuoteTick
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.events import OrderFilled, OrderRejected
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.trading.strategy import Strategy, StrategyConfig

from src.common.polymarket import PolymarketOrderHelpers


VALID_MODES = ("data", "limit", "market_buy")
LIMIT_OFFSET = Decimal("0.05")
MIN_PRICE = Decimal("0.01")
MAX_PRICE = Decimal("0.99")


class PolymarketSmokeConfig(StrategyConfig, frozen=True):
    instrument_id: InstrumentId
    mode: str = "data"
    quantity: Decimal = Decimal("5")
    limit_price: Optional[Decimal] = None


class PolymarketSmokeStrategy(Strategy):
    def __init__(self, config: PolymarketSmokeConfig) -> None:
        super().__init__(config)
        self.instrument_id = config.instrument_id
        self.mode = config.mode
        self.quantity = config.quantity
        self.limit_price = config.limit_price
        self._helpers: Optional[PolymarketOrderHelpers] = None
        self._traded = False
        self._got_first_quote = False

    def on_start(self) -> None:
        if self.mode not in VALID_MODES:
            self.log.error(f"Invalid mode '{self.mode}'; expected one of {VALID_MODES}")
            self.stop()
            return

        instrument = self.cache.instrument(self.instrument_id)
        if instrument is None:
            self.log.error(f"Instrument {self.instrument_id} not in cache; stopping")
            self.stop()
            return

        self._helpers = PolymarketOrderHelpers(self)
        self.subscribe_quote_ticks(self.instrument_id)
        self.log.info(
            f"smoke start instrument={self.instrument_id} mode={self.mode} "
            f"quantity={self.quantity} limit_price={self.limit_price}"
        )

    def on_quote_tick(self, tick: QuoteTick) -> None:
        if not self._got_first_quote:
            self._got_first_quote = True
            self.log.info(f"first quote bid={tick.bid_price} ask={tick.ask_price}")

        if self.mode == "data" or self._traded or self._helpers is None:
            return

        if self.mode == "limit":
            price = self.limit_price
            if price is None:
                price = Decimal(str(tick.bid_price)) - LIMIT_OFFSET
            price = max(MIN_PRICE, min(MAX_PRICE, price))
            self._helpers.submit_post_only_limit(
                side=OrderSide.BUY,
                price=price,
                quantity=self.quantity,
                tag="smoke_limit",
            )
            self._traded = True
            return

        if self.mode == "market_buy":
            self._helpers.submit_market_buy_quote(
                quote_amount=self.quantity,
                tag="smoke_mkt",
            )
            self._traded = True

    def on_order_submitted(self, event) -> None:
        self.log.info(f"submitted client_order_id={event.client_order_id}")

    def on_order_accepted(self, event) -> None:
        venue_order_id = getattr(event, "venue_order_id", None)
        self.log.info(
            f"accepted client_order_id={event.client_order_id} venue_order_id={venue_order_id}"
        )

    def on_order_filled(self, event: OrderFilled) -> None:
        last_qty = getattr(event, "last_qty", None)
        last_px = getattr(event, "last_px", None)
        self.log.info(
            f"filled client_order_id={event.client_order_id} last_qty={last_qty} "
            f"last_px={last_px}"
        )

    def on_order_rejected(self, event: OrderRejected) -> None:
        reason = getattr(event, "reason", "")
        self.log.error(f"rejected client_order_id={event.client_order_id} reason={reason}")

    def on_stop(self) -> None:
        open_orders = list(
            self.cache.orders_open(instrument_id=self.instrument_id, strategy_id=self.id)
        )
        for order in open_orders:
            self.cancel_order(order)
        self.log.info(f"stop: cancelled {len(open_orders)} open orders")

    @classmethod
    def from_cli_args(cls, _bars, args: argparse.Namespace) -> "PolymarketSmokeStrategy":
        config = PolymarketSmokeConfig(
            instrument_id=args.instrument_id,
            mode=args.mode,
            quantity=Decimal(str(args.quantity)),
            limit_price=Decimal(str(args.limit_price)) if args.limit_price is not None else None,
        )
        return cls(config=config)


STRATEGY_CLASS = PolymarketSmokeStrategy


def add_strategy_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--quantity",
        type=str,
        default="5",
        help="Shares (limit) or pUSD notional (market_buy). Default: 5",
    )
    parser.add_argument(
        "--limit-price",
        type=str,
        default=None,
        help="Limit price 0.01–0.99. Defaults to (bid - 0.05) on first quote.",
    )
