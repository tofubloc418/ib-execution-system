"""Patch InteractiveBrokersClient.sendMsg for ibapi msgId + body signature.

``ibapi.client.EClient.sendMsg`` is ``sendMsg(self, msgId: int, msg: str)`` and uses
``comm.make_msg(msgId, useRawIntMsgId, msg)``. Nautilus 1.222 still overrides
``sendMsg(self, msg)`` and ``comm.make_msg(msg)``, which does not exist on current
``nautilus_ibapi`` — at runtime EClient passes (msgId, msg), so Python raises
``sendMsg() takes 2 positional arguments but 3 were given`` (IB error 550).

Applied automatically by ``make setup``. Manual invocation:

    uv run patches/patch_nautilus_ib_client_sendmsg.py

Or re-run every patch in the folder:

    make patch-nautilus-ib
"""

from __future__ import annotations

import sys
from pathlib import Path


IMPORT_LINE = "from ibapi.server_versions import MIN_SERVER_VER_PROTOBUF\n"
IMPORT_MARKER = "# patched ibapi MIN_SERVER_VER_PROTOBUF import\n"

OLD_SENDMSG = """    def sendMsg(self, msg):
        \"\"\"
        Override the logging for ibapi EClient.sendMsg.
        \"\"\"
        full_msg = comm.make_msg(msg)
        self._log.debug(f"TWS API request sent: function={current_fn_name(1)} msg={full_msg}")
        self._eclient.conn.sendMsg(full_msg)"""

NEW_SENDMSG = """    def sendMsg(self, msgId: int, msg: str):  # patched ibapi sendMsg
        \"\"\"
        Override the logging for ibapi EClient.sendMsg.
        \"\"\"
        use_raw = self._eclient.serverVersion() >= MIN_SERVER_VER_PROTOBUF
        full_msg = comm.make_msg(msgId, use_raw, msg)
        self._log.debug(f"TWS API request sent: function={current_fn_name(1)} msg={full_msg}")
        self._eclient.conn.sendMsg(full_msg)"""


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
        / "client.py"
    )
    if not path.is_file():
        print(f"Expected file missing: {path}", file=sys.stderr)
        return 1

    text = path.read_text(encoding="utf-8")
    if "# patched ibapi sendMsg" in text:
        print(f"Already patched: {path}")
        return 0
    if OLD_SENDMSG not in text:
        print(
            f"Expected sendMsg block not found (upstream may have fixed it). Check: {path}",
            file=sys.stderr,
        )
        return 1

    anchor = "from ibapi.utils import current_fn_name\n"
    if IMPORT_MARKER not in text:
        if IMPORT_LINE.strip() in text:
            pass
        elif anchor not in text:
            print(f"Import anchor not found in {path}", file=sys.stderr)
            return 1
        else:
            text = text.replace(
                anchor,
                anchor + IMPORT_MARKER + IMPORT_LINE,
                1,
            )

    path.write_text(text.replace(OLD_SENDMSG, NEW_SENDMSG, 1), encoding="utf-8")
    print(f"Patched: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
