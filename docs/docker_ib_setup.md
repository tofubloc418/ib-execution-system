# Docker and Interactive Brokers (paper)

How to run IB Gateway with Docker and connect NautilusTrader live code (`src/live/runner.py`).

## Prerequisites

- Docker Desktop running (Windows: [Docker Desktop install](https://docs.docker.com/desktop/install/windows-install/))
- Live extras: `uv sync --extra live`
- Environment variables in `.env` (see `.env.example`):

  - `TWS_USERID` — IB username (same name the `gnzsnz/ib-gateway` image expects; the live runner also accepts `TWS_USERNAME`)
  - `TWS_PASSWORD`
  - `TWS_ACCOUNT` — paper account id (e.g. `DU123456`)

Do not commit `.env` (it is gitignored).

## Option A — Runner-managed container (default)

`src/live/runner.py` uses `DockerizedIBGatewayConfig` unless you pass `--use-standalone`. It pulls `gnzsnz/ib-gateway`, starts the container, waits until the gateway is ready, then connects on loopback. Stopping the runner (Ctrl+C) tears down the container it started.

```bash
uv run src/live/runner.py --strategy test.test_strategy --ticker AAPL
```

Requires `TWS_USERID` or `TWS_USERNAME`, plus `TWS_PASSWORD` and `TWS_ACCOUNT`.

## Option B — Standalone container

Use this if you want the gateway to keep running after you stop the strategy.

**Paper port mapping:** map host `4002` to container `4004` (socat forwards to Gateway on localhost inside the container). Mapping `4002:4002` breaks API access from the host.

```bash
docker run -d \
  --name ib-gateway \
  --env-file .env \
  -e TRADING_MODE=paper \
  -p 127.0.0.1:4002:4004 \
  ghcr.io/gnzsnz/ib-gateway:stable
```

Wait until `docker logs ib-gateway` shows a line containing `Forking :::`. Then:

```bash
uv run src/live/runner.py --strategy test.test_strategy --ticker AAPL \
  --use-standalone --ibg-host 127.0.0.1 --ibg-port 4002
```

**VNC (optional):** set `VNC_SERVER_PASSWORD` and publish `5900`:

```bash
docker run -d \
  --name ib-gateway \
  --env-file .env \
  -e TRADING_MODE=paper \
  -e VNC_SERVER_PASSWORD=your_vnc_password \
  -p 127.0.0.1:4002:4004 \
  -p 127.0.0.1:5900:5900 \
  ghcr.io/gnzsnz/ib-gateway:stable
```

Connect a VNC client to `127.0.0.1:5900`. If the container already exists but is stopped, use `docker start ib-gateway` (new `-e`/`-p` flags require `docker rm` and a fresh `docker run`).

### Instruments and venues

The live runner builds `instrument_id` as `{ticker}.{venue}` (defaults: stock `AAPL` + `NASDAQ`). Examples from `src/live/runner.py` docstring: after-hours futures `--ticker MES --venue CME`, FX `--ticker EUR/USD --venue IDEALPRO --volume 10000`.

## Ports (gnzsnz image)

| Location | Paper | Live |
|----------|-------|------|
| Host | 4002 | 4001 |
| Container (socat entry) | 4004 | 4003 |

## Delayed market data

Without paid subscriptions, IB may serve delayed data. The adapter is configured for delayed/frozen where applicable. `test.test_strategy` is bar-count driven, so delayed bars are enough for smoke tests.

## Vendor patches

If you see IB adapter errors after `uv sync`, run `make setup` or `make patch-nautilus-ib` so `patches/apply_all.py` runs. Details: [nautilus_ib_connection_patch.md](nautilus_ib_connection_patch.md).

## Debugging

1. **Gateway not ready** — follow logs until `Forking :::`. Login or 2FA errors mean the API is not up yet.
2. **Port closed on host** — e.g. PowerShell `Test-NetConnection -ComputerName 127.0.0.1 -Port 4002`. Wrong `-p` mapping is the usual cause.
3. **Raw handshake test** — `uv run scripts/test_ib_gateway_connection.py` (see script docstring).
4. **“Existing session detected”** — another IB session is open, or IBC is waiting on a dialog; close other sessions or use VNC once, or configure IBC per image docs.
5. **Python stack traces in IB client code** — re-run patches; upgrade/downgrade `nautilus-trader` may require `make patch-nautilus-ib` again.

## Troubleshooting table

| Symptom | Likely cause | What to try |
|---------|--------------|-------------|
| No TCP on 4002 | Wrong Docker `-p` | Paper: `-p 127.0.0.1:4002:4004` |
| `DockerException` | Docker not running | Start Docker Desktop |
| Timeout at startup | Slow login | Wait for `Forking :::`; `DockerizedIBGatewayConfig.timeout` is 300s in code |
| Account errors | Wrong `TWS_ACCOUNT` | Paper id from IB Client Portal |
| `nautilus_ibapi` / import errors | Missing extras | `uv sync --extra live` |
| `sendMsg` / `interpret` / `ContractDetails` type errors | Adapter vs ibapi mismatch | `make patch-nautilus-ib` |
| Version string never arrives | Gateway build vs client | Prefer `ghcr.io/gnzsnz/ib-gateway:stable`; see logs and test script |
