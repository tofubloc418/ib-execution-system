"""Patch nautilus_trader IB connection handshake bug (decoder None before server version).

Applied automatically by ``make setup``. Manual invocation:

    uv run patches/patch_nautilus_ib_connection.py

Or re-run every patch in the folder:

    make patch-nautilus-ib
"""

from __future__ import annotations

import sys
from pathlib import Path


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
        / "connection.py"
    )
    if not path.is_file():
        print(f"Expected file missing: {path}", file=sys.stderr)
        return 1

    text = path.read_text(encoding="utf-8")
    buggy = "        self._eclient.decoder.serverVersion = server_version\n"
    marker = "see repo docs/nautilus_ib_connection_patch.md"

    if marker in text:
        print(f"Already patched: {path}")
        return 0
    if buggy not in text:
        print(
            f"No buggy line found (upstream may have fixed it). Check: {path}",
            file=sys.stderr,
        )
        return 0

    replacement = (
        "        # Decoder is created immediately after _receive_server_info(); ibapi EClient has no\n"
        "        # decoder yet here (see repo docs/nautilus_ib_connection_patch.md).\n"
    )
    path.write_text(text.replace(buggy, replacement, 1), encoding="utf-8")
    print(f"Patched: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
