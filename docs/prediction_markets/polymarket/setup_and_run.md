# Polymarket: setup and run

Bare-minimum steps to run the in-repo Polymarket smoke harness ([src/live/polymarket_runner.py](../../../src/live/polymarket_runner.py) + [src/strategies/test/polymarket_smoke.py](../../../src/strategies/test/polymarket_smoke.py)). For background and design rationale, see [simple_trading_implementation.md](simple_trading_implementation.md).

## Install

```bash
uv sync --extra polymarket
```

This pulls Polymarket adapter dependencies. No container is required — the Polymarket CLOB is a public HTTPS/WebSocket endpoint (contrast with [docs/docker_ib_setup.md](../../docker_ib_setup.md)).

## Environment

Copy [.env.example](../../../.env.example) to `.env` and fill these:

| Variable | Required for | Purpose |
|----------|--------------|---------|
| `POLYMARKET_PK` | all modes | Polygon private key used for L1 signing |
| `POLYMARKET_FUNDER` | proxy `signature_type` 1/2 | Funder wallet address |
| `POLYMARKET_API_KEY` | `limit`, `market_buy` | L2 API credential |
| `POLYMARKET_API_SECRET` | `limit`, `market_buy` | L2 API credential |
| `POLYMARKET_PASSPHRASE` | `limit`, `market_buy` | L2 API credential |
| `POLYMARKET_SIGNATURE_TYPE` | optional | Default for `--signature-type` (0/1/2) |
| `POLYMARKET_CONDITION_ID` | optional | Default for `--condition-id` |
| `POLYMARKET_TOKEN_ID` | optional | Default for `--token-id` |

L2 credentials must be derived once via the upstream `create_api_key.py` script; allowances must be set once via `set_allowances.py`. Both scripts are documented in [simple_trading_implementation.md](simple_trading_implementation.md).

## Pick a market

From the Polymarket UI, pick a liquid politics/macro/crypto market and copy its `condition_id` plus the outcome `token_id` for YES or NO.

## Commands

Data-only smoke (no orders, no API keys needed):

```bash
make polymarket-smoke
```

Or directly, with an explicit market:

```bash
uv run src/live/polymarket_runner.py --strategy test.polymarket_smoke --mode data \
  --condition-id 0x... --token-id 8441...
```

Post-only limit BUY at a chosen price:

```bash
uv run src/live/polymarket_runner.py --strategy test.polymarket_smoke --mode limit \
  --condition-id 0x... --token-id 8441... --quantity 5 --limit-price 0.40
```

Market BUY using pUSD notional (quote quantity):

```bash
uv run src/live/polymarket_runner.py --strategy test.polymarket_smoke --mode market_buy \
  --condition-id 0x... --token-id 8441... --quantity 5
```

## Logs to watch

| Log line | Meaning |
|----------|---------|
| `[polymarket_runner] env loaded` | `.env` parsed |
| `[polymarket_runner] creds ok signature_type=...` | All required env vars present |
| `[polymarket_runner] resolved instrument_id=...` | `condition_id` + `token_id` → `InstrumentId` |
| `[polymarket_runner] factories registered` | Adapter wired into `TradingNode` |
| `smoke start instrument=... mode=...` | Strategy started; subscriptions placed |
| `first quote bid=... ask=...` | Live data flowing |
| `Polymarket limit submit ...` / `Polymarket market BUY (quote) submit ...` | Order built and submitted |
| `submitted client_order_id=...` | Engine accepted the submit |
| `accepted client_order_id=... venue_order_id=...` | Venue acked |
| `filled client_order_id=... last_qty=... last_px=...` | Trade happened |
| `rejected client_order_id=... reason=...` | Venue / adapter rejection — read `reason` |

## Troubleshooting

| Symptom | Likely cause |
|---------|--------------|
| `Error: environment variable 'POLYMARKET_PK' is not set` | `.env` missing keys or not loaded from project root |
| Stuck at `factories registered` with no `first quote` | Wrong `condition_id` / `token_id`, market closed/illiquid, or network blocked |
| `rejected ... reason=not enough balance/allowance` | Run upstream `set_allowances.py` and verify pUSD balance |
| `rejected ... reason=invalid signature` | `signature_type` does not match the wallet flow used to create the account |
| Connection retries on startup | Check Polygon RPC reachability and CLOB host availability |
