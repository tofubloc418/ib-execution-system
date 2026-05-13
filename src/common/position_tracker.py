"""Live position and order state reconciliation for any Nautilus strategy.

Usage:
    tracker = PositionTracker(strategy)
    tracker.sync("bar")           # call on every bar / event
    tracker.position_qty          # current net long qty (0 when flat)
    tracker.has_working_order(OrderSide.BUY)
"""

from __future__ import annotations

from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.trading.strategy import Strategy

from src.common.type_utils import nautilus_to_int


class PositionTracker:
    """Reconciles open positions and working orders from the live cache."""

    def __init__(self, strategy: Strategy) -> None:
        self._strategy = strategy
        self.position_qty: int = 0
        self.trades_completed: int = 0
        self._active_position_ids: set[str] = set()

    @property
    def _instrument_id(self) -> InstrumentId | None:
        return getattr(self._strategy, "instrument_id", None)

    def open_positions(self):
        instrument_id = self._instrument_id
        if instrument_id is None:
            return []
        return list(
            self._strategy.cache.positions_open(
                instrument_id=instrument_id,
                strategy_id=self._strategy.id,
            )
        )

    def working_orders(self, side: OrderSide | None = None):
        instrument_id = self._instrument_id
        if instrument_id is None:
            return []

        filters: dict = {
            "instrument_id": instrument_id,
            "strategy_id": self._strategy.id,
        }
        if side is not None:
            filters["side"] = side

        orders: dict = {}
        for order in self._strategy.cache.orders_open(**filters):
            orders[str(order.id)] = order
        for order in self._strategy.cache.orders_inflight(**filters):
            orders[str(order.id)] = order
        return list(orders.values())

    def has_working_order(self, side: OrderSide) -> bool:
        return bool(self.working_orders(side=side))

    @staticmethod
    def _position_signed_qty(position) -> int:
        signed_qty = getattr(position, "signed_qty", None)
        if signed_qty is not None:
            return nautilus_to_int(signed_qty)

        qty = nautilus_to_int(getattr(position, "quantity", None))
        if getattr(position, "is_short", False):
            return -qty
        return qty

    def sync(self, reason: str) -> None:
        """Reconcile position_qty from the live cache.

        Automatically increments trades_completed when a position closes.
        """
        positions = self.open_positions()
        open_ids = {str(p.id) for p in positions}
        new_qty = max(0, sum(self._position_signed_qty(p) for p in positions))

        prev_qty = self.position_qty
        prev_ids = set(self._active_position_ids)

        self.position_qty = new_qty
        self._active_position_ids = open_ids

        if prev_qty <= 0 < new_qty:
            pass  # transition handled by caller (reset bar counters, etc.)

        if prev_qty > 0 and new_qty == 0:
            self.trades_completed += 1

        if prev_qty != new_qty or prev_ids != open_ids:
            self._strategy.log.info(
                f"State sync ({reason}) position_qty={self.position_qty} "
                f"open_positions={sorted(open_ids)} "
                f"working_buys={len(self.working_orders(OrderSide.BUY))} "
                f"working_sells={len(self.working_orders(OrderSide.SELL))} "
                f"trades_done={self.trades_completed}"
            )
