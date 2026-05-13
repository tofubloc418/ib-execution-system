"""Patch InteractiveBrokersClient._process_message for ibapi msgId + protobuf framing.

``ibapi.client.EClient.run`` strips a leading message id (4-byte big-endian when
``serverVersion >= MIN_SERVER_VER_PROTOBUF``), then calls
``decoder.interpret(fields, msgId)`` or ``decoder.processProtoBuf(text, msgId)``.
Nautilus 1.222 still does ``read_fields(msg)`` on the full payload and
``interpret(fields)`` without ``msgId``, which raises
``TypeError: interpret() missing 1 required positional argument: 'msgId'``.

Depends on: ``patch_nautilus_ib_client_sendmsg.py`` (adds ``MIN_SERVER_VER_PROTOBUF`` import)
  or ensure ``from ibapi.server_versions import MIN_SERVER_VER_PROTOBUF`` exists.

Applied automatically by ``make setup``. Manual invocation:

    uv run patches/patch_nautilus_ib_process_message.py

Or re-run every patch in the folder:

    make patch-nautilus-ib
"""

from __future__ import annotations

import sys
from pathlib import Path


MARKER = "# patched ibapi decoder interpret msgId"

OLD = """    async def _process_message(self, msg: str) -> bool:
        \"\"\"
        Process a single message from TWS/Gateway.

        Parameters
        ----------
        msg : str
            The message to be processed.

        Returns
        -------
        bool

        \"\"\"
        if len(msg) > MAX_MSG_LEN:
            await self.process_error(
                req_id=NO_VALID_ID,
                error_code=BAD_LENGTH.code(),
                error_string=f"{BAD_LENGTH.msg()}:{len(msg)}:{msg}",
            )

            return False

        fields: tuple[bytes] = comm.read_fields(msg)
        self._log.debug(f"Msg received: {msg}")
        self._log.debug(f"Msg received fields: {fields}")

        # The decoder identifies the message type based on its payload (e.g., open
        # order, process real-time ticks, etc.) and then calls the corresponding
        # method from the EWrapper. Many of those methods are overridden in the client
        # manager and handler classes to support custom processing required for Nautilus.
        await asyncio.to_thread(self._eclient.decoder.interpret, fields)

        return True"""

NEW = """    async def _process_message(self, msg: bytes) -> bool:  # patched ibapi decoder interpret msgId
        \"\"\"
        Process a single message from TWS/Gateway.

        Mirrors ``EClient.run`` message framing: leading ``msgId``, then either protobuf
        payload or null-terminated fields (see ``ibapi.client``).

        Parameters
        ----------
        msg : bytes
            The message payload (after the size prefix from ``read_msg``).

        Returns
        -------
        bool

        \"\"\"
        if len(msg) > MAX_MSG_LEN:
            await self.process_error(
                req_id=NO_VALID_ID,
                error_code=BAD_LENGTH.code(),
                error_string=f"{BAD_LENGTH.msg()}:{len(msg)}:{msg!r}",
            )

            return False

        if self._eclient.serverVersion() >= MIN_SERVER_VER_PROTOBUF:
            msg_id = int.from_bytes(msg[:4], "big")
            text = msg[4:]
        else:
            _nul = bytes([0])
            null_at = msg.index(_nul)
            msg_id = int(msg[:null_at])
            text = msg[null_at + len(_nul) :]

        self._log.debug(f"Msg received id={msg_id} payload_len={len(text)}")

        if msg_id > PROTOBUF_MSG_ID:
            msg_id -= PROTOBUF_MSG_ID
            await asyncio.to_thread(self._eclient.decoder.processProtoBuf, text, msg_id)
        else:
            fields: tuple[bytes, ...] = comm.read_fields(text)
            self._log.debug(f"Msg received fields: {fields}")
            await asyncio.to_thread(self._eclient.decoder.interpret, fields, msg_id)

        return True"""

BARLINE = "from ibapi.common import BarData\n"
BARLINE_PROTO = "from ibapi.common import BarData, PROTOBUF_MSG_ID\n"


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
    if MARKER in text:
        print(f"Already patched: {path}")
        return 0
    if OLD not in text:
        print(
            f"Expected _process_message block not found (upstream may have changed). Check: {path}",
            file=sys.stderr,
        )
        return 1
    if "MIN_SERVER_VER_PROTOBUF" not in text:
        print(
            "MIN_SERVER_VER_PROTOBUF not found; run patch_nautilus_ib_client_sendmsg.py first.",
            file=sys.stderr,
        )
        return 1

    if "PROTOBUF_MSG_ID" not in text:
        if BARLINE not in text:
            print(f"Expected import line not found: {BARLINE.strip()}", file=sys.stderr)
            return 1
        text = text.replace(BARLINE, BARLINE_PROTO, 1)

    path.write_text(text.replace(OLD, NEW, 1), encoding="utf-8")
    print(f"Patched: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
