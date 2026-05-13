"""Instrument resolution and price-type helpers shared across strategies."""

from __future__ import annotations

from typing import Optional

from nautilus_trader.model.identifiers import InstrumentId, Symbol, Venue

FX_VENUES = frozenset({"IDEALPRO"})


def resolve_instrument(
    cache,
    ticker: str,
    venue: str,
) -> Optional[InstrumentId]:
    """Resolve an InstrumentId from the cache, falling back to manual construction."""
    try:
        instruments = cache.instruments()
        matching = [
            inst
            for inst in instruments
            if inst.id.symbol.value == ticker and inst.id.venue.value == venue
        ]
        if not matching:
            matching = [inst for inst in instruments if inst.id.symbol.value == ticker]
        if matching:
            return matching[0].id
    except Exception:
        pass

    return InstrumentId(symbol=Symbol(ticker), venue=Venue(venue))


def resolve_price_type(price_type_enum, instrument_id: InstrumentId, ticker: str):
    """Return PriceType.MID for FX instruments, PriceType.LAST otherwise."""
    venue = instrument_id.venue.value if instrument_id is not None else ""
    if venue in FX_VENUES or "/" in ticker:
        return price_type_enum.MID
    return price_type_enum.LAST
