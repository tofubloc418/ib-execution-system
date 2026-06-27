"""Polymarket-specific helpers shared across strategies."""

from __future__ import annotations

from decimal import Decimal
from typing import Optional

from nautilus_trader.adapters.polymarket.common.symbol import get_polymarket_instrument_id
from nautilus_trader.model.enums import OrderSide, TimeInForce
from nautilus_trader.model.identifiers import ClientOrderId, InstrumentId
from nautilus_trader.trading.strategy import Strategy


def build_instrument_id(condition_id: str, token_id: str) -> InstrumentId:
    return get_polymarket_instrument_id(condition_id, token_id)


class PolymarketOrderHelpers:
    """Object-oriented wrapper around Polymarket order submission semantics."""

    def __init__(self, strategy: Strategy) -> None:
        self._s = strategy

    def _instrument(self):
        instrument_id = getattr(self._s, "instrument_id", None)
        if instrument_id is None:
            self._s.log.error("PolymarketOrderHelpers: strategy.instrument_id is not set")
            return None
        instrument = self._s.cache.instrument(instrument_id)
        if instrument is None:
            self._s.log.error(f"PolymarketOrderHelpers: instrument not in cache for {instrument_id}")
        return instrument

    def _make_client_order_id(self, tag: str) -> ClientOrderId:
        return ClientOrderId(f"{tag}-{self._s.clock.timestamp_ns()}")

    def submit_post_only_limit(
        self,
        *,
        side: OrderSide,
        price: Decimal,
        quantity: Decimal,
        tag: str,
        tif: TimeInForce = TimeInForce.GTC,
    ) -> None:
        instrument = self._instrument()
        if instrument is None:
            return

        client_order_id = self._make_client_order_id(tag)
        order = self._s.order_factory.limit(
            instrument_id=instrument.id,
            order_side=side,
            quantity=instrument.make_qty(quantity),
            price=instrument.make_price(price),
            time_in_force=tif,
            post_only=True,
            client_order_id=client_order_id,
        )
        self._s.log.info(
            f"Polymarket limit submit side={side.name} price={price} qty={quantity} "
            f"tif={tif.name} tag={tag} client_order_id={client_order_id}"
        )
        self._s.submit_order(order)

    def submit_market_buy_quote(
        self,
        *,
        quote_amount: Decimal,
        tag: str,
        tif: TimeInForce = TimeInForce.IOC,
    ) -> None:
        instrument = self._instrument()
        if instrument is None:
            return

        client_order_id = self._make_client_order_id(tag)
        order = self._s.order_factory.market(
            instrument_id=instrument.id,
            order_side=OrderSide.BUY,
            quantity=instrument.make_qty(quote_amount),
            time_in_force=tif,
            quote_quantity=True,
            client_order_id=client_order_id,
        )
        self._s.log.info(
            f"Polymarket market BUY (quote) submit pUSD={quote_amount} tif={tif.name} "
            f"tag={tag} client_order_id={client_order_id}"
        )
        self._s.submit_order(order)

    def submit_market_sell_base(
        self,
        *,
        quantity: Decimal,
        tag: str,
        tif: TimeInForce = TimeInForce.IOC,
    ) -> None:
        instrument = self._instrument()
        if instrument is None:
            return

        client_order_id = self._make_client_order_id(tag)
        order = self._s.order_factory.market(
            instrument_id=instrument.id,
            order_side=OrderSide.SELL,
            quantity=instrument.make_qty(quantity),
            time_in_force=tif,
            client_order_id=client_order_id,
        )
        self._s.log.info(
            f"Polymarket market SELL (base) submit qty={quantity} tif={tif.name} "
            f"tag={tag} client_order_id={client_order_id}"
        )
        self._s.submit_order(order)


__all__ = ["PolymarketOrderHelpers", "build_instrument_id"]
