"""Safe type coercion utilities for Nautilus objects."""

from __future__ import annotations


def nautilus_to_int(value) -> int:
    """Convert a Nautilus Quantity / Decimal / Price / plain value to int."""
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value))

    for attr in ("as_int", "to_int", "as_double"):
        method = getattr(value, attr, None)
        if callable(method):
            try:
                result = method()
                return int(round(result)) if isinstance(result, float) else int(result)
            except Exception:
                pass

    try:
        return int(value)
    except Exception:
        try:
            return int(round(float(str(value).replace("_", ""))))
        except Exception:
            return 0


def call_bool_attr(obj, attr_name: str) -> bool:
    """Safely read a bool attribute that may be a property or a method."""
    value = getattr(obj, attr_name, False)
    return value() if callable(value) else bool(value)
