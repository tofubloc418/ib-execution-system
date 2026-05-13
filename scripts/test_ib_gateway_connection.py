"""
Minimal test: connect to IB Gateway on 127.0.0.1:4002, send the API version handshake,
and print whatever the server sends back (or "no data" if nothing arrives).

Usage (from project root):
    uv run scripts/test_ib_gateway_connection.py [--host 127.0.0.1] [--port 4002]

If the gateway is up and speaking the same protocol, you should see raw bytes or
decoded text from the server. If you see "No data received within 5s", the gateway
may not be ready, the port may be wrong, or the server may be using a different
protocol (e.g. protobuf) and not responding to the text handshake.
"""

import argparse
import socket
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))


def main() -> None:
    parser = argparse.ArgumentParser(description="Test IB Gateway connection (send version, print reply)")
    parser.add_argument("--host", default="127.0.0.1", help="Gateway host")
    parser.add_argument("--port", type=int, default=4002, help="Gateway port (4002 = paper)")
    args = parser.parse_args()

    try:
        from ibapi import comm
        from ibapi.server_versions import MIN_CLIENT_VER, MAX_CLIENT_VER
    except ImportError:
        print("Install live extras: uv sync --extra live", file=sys.stderr)
        sys.exit(1)

    v100prefix = "API\0"
    v100version = f"v{MIN_CLIENT_VER}..{MAX_CLIENT_VER}"
    msg = comm.make_initial_msg(v100version)
    payload = v100prefix.encode("ascii") + msg

    print(f"Connecting to {args.host}:{args.port} ...")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(5.0)
    try:
        sock.connect((args.host, args.port))
    except OSError as e:
        print(f"Connect failed: {e}")
        sys.exit(1)

    print("Sending version handshake ...")
    sock.sendall(payload)

    print("Waiting for server response (5s timeout) ...")
    try:
        data = sock.recv(4096)
    except socket.timeout:
        data = b""
    finally:
        sock.close()

    if not data:
        print("No data received within 5s. Gateway may not be ready or may use a different protocol.")
        sys.exit(1)
    print(f"Received {len(data)} bytes:")
    print(data)
    try:
        print("As text (ignore garbage):", data.decode("ascii", errors="replace"))
    except Exception:
        pass


if __name__ == "__main__":
    main()
