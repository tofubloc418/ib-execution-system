"""Patch InteractiveBrokersEWrapper.error for ibapi + Nautilus connection.py.

1. ibapi decoder calls::
       error(reqId, errorTime, errorCode, errorString, advancedOrderRejectJson)

2. ``connection.py`` on TimeoutError / ConnectionError still calls::
       error(NO_VALID_ID, CONNECT_FAIL.code(), CONNECT_FAIL.msg())
   i.e. ``(reqId, errorCode, errorString)`` with **no** ``errorTime``.

Nautilus 1.222 added ``errorTime`` to match (1), which breaks (2):
``TypeError: ... missing 1 required positional argument: 'errorString'``.

This script replaces ``error`` with a small ``*args`` dispatcher that supports both.

Applied automatically by ``make setup``. Manual invocation:

    uv run patches/patch_nautilus_ib_wrapper_error.py

Or re-run every patch in the folder:

    make patch-nautilus-ib
"""

from __future__ import annotations

import sys
from pathlib import Path


MARKER = "# patched ibapi error *args compat (connection + decoder)"

# Previous patch (fixed arity + errorTime) — replace with *args version
BLOCK_FIXED_ARITY = """    def error(
        self,
        reqId: TickerId,
        errorTime: int,  # patched ibapi MIN_SERVER_VER_ERROR_TIME
        errorCode: int,
        errorString: str,
        advancedOrderRejectJson="",
    ) -> None:
        \"\"\"
        Call this event in response to an error in communication or when TWS needs to
        send a message to the client.
        \"\"\"
        self.logAnswer(current_fn_name(), vars())
        task = partial(
            self._client.process_error,
            req_id=reqId,
            error_code=errorCode,
            error_string=errorString,
            advanced_order_reject_json=advancedOrderRejectJson,
        )
        self._client.submit_to_msg_handler_queue(task)"""

# Stock Nautilus 1.222 (no errorTime)
BLOCK_STOCK = """    def error(
        self,
        reqId: TickerId,
        errorCode: int,
        errorString: str,
        advancedOrderRejectJson="",
    ) -> None:
        \"\"\"
        Call this event in response to an error in communication or when TWS needs to
        send a message to the client.
        \"\"\"
        self.logAnswer(current_fn_name(), vars())
        task = partial(
            self._client.process_error,
            req_id=reqId,
            error_code=errorCode,
            error_string=errorString,
            advanced_order_reject_json=advancedOrderRejectJson,
        )
        self._client.submit_to_msg_handler_queue(task)"""

BLOCK_NEW = (
    """    def error(self, reqId: TickerId, *args) -> None:
        """
    + MARKER
    + """
        \"\"\"
        ibapi: (reqId, errorTime, errorCode, errorString, advancedOrderRejectJson?).
        connection.py failures: (reqId, errorCode, errorString).
        \"\"\"
        advancedOrderRejectJson = ""
        if len(args) == 2:
            errorCode, errorString = int(args[0]), str(args[1])
        elif len(args) == 3:
            a, b, c = args
            if isinstance(a, int) and isinstance(b, int) and a > 1_000_000_000 and b < 1_000_000:
                errorCode, errorString = int(b), str(c)
            else:
                errorCode, errorString = int(a), str(b)
                advancedOrderRejectJson = c if c is not None else ""
        elif len(args) >= 4:
            errorCode = int(args[1])
            errorString = str(args[2])
            if args[3] is not None:
                advancedOrderRejectJson = args[3]
        else:
            errorCode, errorString = -1, f"InteractiveBrokersEWrapper.error: unexpected args={args!r}"

        self.logAnswer(current_fn_name(), vars())
        task = partial(
            self._client.process_error,
            req_id=reqId,
            error_code=errorCode,
            error_string=errorString,
            advanced_order_reject_json=advancedOrderRejectJson,
        )
        self._client.submit_to_msg_handler_queue(task)"""
)


def main() -> int:
    try:
        import nautilus_trader as nt
    except ImportError:
        print("nautilus_trader is not installed. Run: uv sync [--extra live]", file=sys.stderr)
        return 1

    path = (
        Path(nt.__file__).resolve().parent
        / "adapters"
        / "interactive_brokers"
        / "client"
        / "wrapper.py"
    )
    if not path.is_file():
        print(f"Expected file missing: {path}", file=sys.stderr)
        return 1

    text = path.read_text(encoding="utf-8")
    if MARKER in text:
        print(f"Already patched (compat): {path}")
        return 0

    if BLOCK_FIXED_ARITY in text:
        path.write_text(text.replace(BLOCK_FIXED_ARITY, BLOCK_NEW, 1), encoding="utf-8")
        print(f"Patched (fixed-arity -> *args compat): {path}")
        return 0

    if BLOCK_STOCK in text:
        path.write_text(text.replace(BLOCK_STOCK, BLOCK_NEW, 1), encoding="utf-8")
        print(f"Patched (stock -> *args compat): {path}")
        return 0

    print(
        f"No recognized `error` block to replace. Inspect: {path}",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
