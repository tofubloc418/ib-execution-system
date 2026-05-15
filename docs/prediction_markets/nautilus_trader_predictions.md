# NautilusTrader and prediction markets

This document summarizes what **NautilusTrader** provides for prediction-market connectivity today, compares **Polymarket** and **Kalshi** from an integration standpoint, and lists what this project must implement locally to reach **minimal test trades**.

## Platform choice for NautilusTrader: Polymarket is the viable path today

**Polymarket** is maintained as a **first-party venue adapter** in the NautilusTrader repository:

- Documentation: [`docs/integrations/polymarket.md`](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md) (develop branch).
- API surface: [Polymarket adapter reference](https://nautilustrader.io/docs/latest/api_reference/adapters/polymarket/).
- Live examples: [`examples/live/polymarket/`](https://github.com/nautechsystems/nautilus_trader/tree/develop/examples/live/polymarket/).

**Kalshi** does **not** appear as an official adapter in upstream NautilusTrader (see the project’s [adapter inventory](https://github.com/nautechsystems/nautilus_trader/blob/develop/ADAPTERS.md)). Community work exists (for example forks or extensions oriented at research and Kalshi-themed loaders), but that is separate from installing `nautilus-trader` from PyPI and is not interchangeable with vendor-supported Polymarket packaging.

**Conclusion:** For integration work that stays aligned with this repo’s current dependency model (`nautilus-trader` from PyPI) and minimizes bespoke venue code, **Polymarket is the practical default**. Kalshi remains documented here for routing, compliance context, and a possible future **custom adapter** or external client.

---

## What NautilusTrader already provides (Polymarket)

Polymarket is integrated against the **Central Limit Order Book (CLOB)** APIs. Instruments are modeled as **`BinaryOption`** contracts; collateral semantics are **`pUSD`** on Polygon ([integration guide](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md)).

### Core adapter components

| Component | Role |
|-----------|------|
| `PolymarketWebSocketClient` | Low-level WebSocket connectivity |
| `PolymarketInstrumentProvider` | Load and parse `BinaryOption` instruments (Gamma metadata, runtime auto-load, etc.) |
| `PolymarketDataClient` | Subscribe to quotes, trades, order book deltas; handles multi-connection WebSocket limits |
| `PolymarketExecutionClient` | Submit and cancel orders, user stream, reconciliation hooks |
| `PolymarketLiveDataClientFactory` / `PolymarketLiveExecClientFactory` | Wired into `TradingNode` via the `POLYMARKET` venue key |

Historically two implementations coexist (Python adapter built on **[py-clob-client-v2](https://github.com/Polymarket/py-clob-client-v2)** and a Rust consolidation path); behavior is largely aligned but not identical ([comparison table](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#python-and-rust-implementations)).

### Market data behavior (high level)

- **Runtime instrument loading:** Subscribing or requesting instruments not yet in cache can trigger a batched Gamma load (debounced); can be disabled for stricter caching.
- **WebSocket scaling:** Polymarket enforces a **per-connection subscription cap** (documented upstream as up to ~500 instruments; Nautilus defaults to **200** per connection with automatic fan-out).

### Execution and order semantics (what the adapter abstracts)

Upstream documents the precise mapping tables; essentials for correctness:

| Area | Behavior |
|------|----------|
| Order types | **`MARKET`** and **`LIMIT`** for binary options; many standard Nautilus stop/trailing/bracket constructs are **not** supported ([table](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#order-types)). |
| Market BUY quantity | Interpreted as **quote notional in pUSD**; use **`quote_quantity=True`** when building market buys ([example](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#quantity-semantics)). |
| Time in force | e.g. `GTC` / `GTD` for resting limits; `IOC` maps to venue **FAK**; `FOK` maps to venue **FOK** ([mapping](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#time-in-force-options)). |
| Post-only | Supported for **`LIMIT`** with `GTC` or `GTD` only ([notes](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#execution-instructions)). |
| Batch submit / cancel | Batch submit (**up to 15** independent limits per REST call); batch cancel aligned with venue ([batch section](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#batch-operations)). |
| Signing | Multiple **signature types** (EOA vs proxy wallets); configured on data/exec client configs ([wallets section](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#wallets-and-accounts)). |

### Ancillary tooling in NautilusTrader

- **`PolymarketDataLoader`** and historical ingestion paths ([rate-limit notes](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#data-loader-rate-limiting)).
- **`PolymarketFeeModel`** for **backtests** aligned with documented taker curves and rebates ([fee model](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#backtest-fee-model)).

### Operational scripts bundled with upstream

These live under **`nautilus_trader/adapters/polymarket/scripts/`** in the upstream tree (referenced from the integration doc):

| Script | Purpose |
|--------|---------|
| `set_allowances.py` | One-time ERC-20 / CTF allowances for the CLOB contracts |
| `create_api_key.py` | Mint API credentials from `POLYMARKET_PK` / `POLYMARKET_FUNDER` |
| `active_markets.py` | Discovery helper for picking live markets |

### Canonical live wiring reference

See **[`examples/live/polymarket/polymarket_exec_tester.py`](https://github.com/nautechsystems/nautilus_trader/blob/develop/examples/live/polymarket/polymarket_exec_tester.py)**:

- Builds a `TradingNodeConfig` with `PolymarketDataClientConfig` and `PolymarketExecClientConfig`.
- Pins `POLYMARKET` clients and registers **`PolymarketLiveDataClientFactory`** / **`PolymarketLiveExecClientFactory`**.
- Resolves an `InstrumentId` via **`get_polymarket_instrument_id(condition_id, token_id)`** and configures `PolymarketInstrumentProviderConfig(load_ids=…)`.

Installation with Polymarket extras ([integration guide — Installation](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#installation)):

```bash
uv pip install "nautilus_trader[polymarket]"
```

---

## What Kalshi gets from NautilusTrader today

**None by default.** Kalshi is a CFTC-regulated exchange with its own REST/WebSocket/API-key model ([Kalshi docs](https://docs.kalshi.com/)). To trade Kalshi inside NautilusTrader you would need either:

1. **A maintained third-party adapter** aligned with your Nautilus version and license terms, or  
2. **A custom adapter** implemented to Nautilus’ integration patterns (`LiveMarketDataClient`, `LiveExecutionClient`, factories, config), plus symbol mapping into Nautilus instrument types acceptable for prediction contracts.

Treat Kalshi integration as a **separate engineering stream** unless or until an official adapter lands in NautilusTrader.

---

## What we implement in this repository for bare-minimum Polymarket smoke trades

NautilusTrader supplies the venue adapter and examples; **`nt-trading-system` currently wires Interactive Brokers live** (`src/live/runner.py`) and generic backtests—not Polymarket. The smallest path to proving execution is therefore **project orchestration**, not reimplementing the CLOB:

### Dependencies

- Declare **`nautilus_trader[polymarket]`** (or equivalent optional extra) alongside the pinned `nautilus-trader` version this repo uses—verify ABI compatibility whenever bumping versions.

### One-time onboarding (outside Python strategy code)

- **Polygon wallet** with **POL** for gas where on-chain txs are needed.
- **pUSD collateral** funded per Polymarket’s bridging/on-ramp flows ([integration overview](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#pusd)).
- Run **`set_allowances.py`** once per signing identity ([instructions](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#setting-allowances-for-polymarket-contracts)).
- Run **`create_api_key.py`** to populate **`POLYMARKET_API_KEY`**, **`POLYMARKET_API_SECRET`**, **`POLYMARKET_PASSPHRASE`** ([API keys section](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#api-keys)).
- Set **`POLYMARKET_PK`**, **`POLYMARKET_FUNDER`**, matching **signature_type** for your wallet topology ([tables](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#wallets-and-accounts)).

### Minimal runtime harness

Implement a **thin live entry point** analogous to **`polymarket_exec_tester.py`**, but importing our **`Strategy`** subclass(es) instead of **`ExecTester`**:

1. **`TradingNodeConfig`** with `POLYMARKET` **data + exec** client configs mirroring upstream example.
2. **`PolymarketInstrumentProviderConfig`** with explicit **`load_ids`** for the instruments you intend to reconcile and trade (recommended for deterministic startup).
3. **`LiveExecEngineConfig`**: tune **reconciliation** for the traded `InstrumentId`(s)—see [`polymarket_exec_tester.py` reconciliation knobs](https://github.com/nautechsystems/nautilus_trader/blob/develop/examples/live/polymarket/polymarket_exec_tester.py).
4. **Register factories**, **`node.build()`**, **`node.run()`** / **`dispose()`** per upstream pattern.

### Strategy-level responsibilities (we own this)

Even with adapter support, prediction markets require **narrow, explicit logic**:

| Concern | Why we implement it |
|--------|---------------------|
| **Instrument selection** | Map human ideas (slug, Gamma URL) → **`condition_id` + outcome `token_id` → `InstrumentId`** (`get_polymarket_instrument_id` or loaders). Discovery can use **`active_markets.py`**. |
| **Order sizing rules** | **Market BUY** must use **`quote_quantity=True`**; limits use **share** quantities ([semantics](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#quantity-semantics)). |
| **Order type / TIF matrix** | Do not rely on equities patterns (stops, reduce-only); restrict to **`LIMIT`** / **`MARKET`** combos the venue honors. |
| **Precision** | Respect tick-size driven rounding; markets have **stricter decimals** ([precision section](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#precision-limits)). |
| **Risk & operational guardrails** | Hard caps on notional, dry-run switches, structured logging—we keep these in-house. |
| **Secrets management** | Never ship keys in-repo; `.env`/secret store parity with `.env.example` conventions. |

### Optional but recommended before “real money”

- Understand **fill normalization** dust thresholds and unknown-submit paths ([upstream sections](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#fill-quantity-normalization) on fills and submits).
- Read **tick-size change epoch handling** for order books ([upstream](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#tick-size-change-handling)).
- Plan cache hygiene (`purge_instrument`, exec-engine purge knobs) if running long sessions rotating many markets ([purging instruments](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#purging-instruments-at-runtime)).

---

## References

| Resource | URL |
|---------|-----|
| NautilusTrader Polymarket integration guide | [`github.com/nautechsystems/nautilus_trader` — `docs/integrations/polymarket.md`](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md) |
| Adapter API reference | [`nautilustrader.io/docs/latest/api_reference/adapters/polymarket/`](https://nautilustrader.io/docs/latest/api_reference/adapters/polymarket/) |
| Live examples | [`github.com/nautechsystems/nautilus_trader` — `examples/live/polymarket`](https://github.com/nautechsystems/nautilus_trader/tree/develop/examples/live/polymarket) |
| Official Polymarket CLOB developer docs | [`docs.polymarket.com/trading/orders/overview`](https://docs.polymarket.com/trading/orders/overview) |
| Official Kalshi API reference | [`docs.kalshi.com`](https://docs.kalshi.com/) |
