"""Shared order-submission helpers for Nautilus strategies."""

from __future__ import annotations

import uuid

from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import OrderSide, TimeInForce
from nautilus_trader.model.identifiers import ClientOrderId
from nautilus_trader.model.objects import Quantity
from nautilus_trader.model.orders import MarketOrder
from nautilus_trader.trading.strategy import Strategy


def submit_market_order(
    strategy: Strategy,
    *,
    side: OrderSide,
    quantity: int,
    client_order_id: str,
    reduce_only: bool = False,
) -> None:
    """Build and submit a GTC market order through the given strategy."""
    order = MarketOrder(
        trader_id=strategy.trader_id,
        strategy_id=strategy.id,
        instrument_id=strategy.instrument_id,
        client_order_id=ClientOrderId(client_order_id),
        order_side=side,
        quantity=Quantity.from_int(quantity),
        time_in_force=TimeInForce.GTC,
        reduce_only=reduce_only,
        init_id=UUID4.from_str(str(uuid.uuid4())),
        ts_init=strategy.clock.timestamp_ns(),
    )
    strategy.log.info(
        f"Submitting {side.name} {order.client_order_id} qty={quantity}"
        f"{' (reduce_only)' if reduce_only else ''}"
    )
    strategy.submit_order(order)
