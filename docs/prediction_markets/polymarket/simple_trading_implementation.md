# Implementing a simple Polymarket connection (non-sports markets)

This guide walks through what you need for a **working Polymarket connection** and **very small, simple trades** using **NautilusTrader**, with emphasis on **non-sports** markets (politics, macro, crypto, finance, etc.). It pairs with the upstream integration reference: [`docs/integrations/polymarket.md`](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md).

## 1. “Paper trading” on Polymarket — what is realistic?

**Polymarket’s official CLOB is production infrastructure**: matched orders settle on **Polygon (chain id 137)** with real collateral (**pUSD**), not a broker-hosted paper account. The [Polymarket CLOB introduction](https://docs.polymarket.com/developers/CLOB/introduction) documents **L1 (wallet) + L2 (API key)** auth against **`https://clob.polymarket.com`** — there is no first-party “paper trading” mode equivalent to Interactive Brokers paper.

Reasonable substitutes:

| Approach | What it gives you | Caveat |
|----------|-------------------|--------|
| **Backtest / sim in Nautilus** | Deterministic, no mainnet capital | Needs historical or catalog data; not proof of live connectivity. |
| **Live rehearsal with minimal size** | Real connectivity, real venue semantics | Still real money and fees; use tiny notionals and strict guards. |
| **Custom CLOB base URL** (advanced) | Nautilus exposes `base_url_http` / `base_url_ws` on Polymarket clients ([config](https://github.com/nautechsystems/nautilus_trader/blob/develop/nautilus_trader/adapters/polymarket/config.py)) | Only valid if you run against an **explicit** test stack you control or trust; not part of Polymarket’s public “happy path”. |

For **integration confidence**, most teams combine **(1)** a data-only or scripted smoke test, then **(2)** one **deliberately tiny** live trade on a **liquid non-sports** market.

---

## 2. Required building blocks (features)

These are the capabilities you must have in place for **any** live CLOB trade path.

### 2.1 Python packaging

- **`nautilus_trader[polymarket]`** — installs Nautilus plus **`py-clob-client-v2`**, the vendor client the Python adapter uses for CLOB signing and REST ([upstream optional extra](https://github.com/nautechsystems/nautilus_trader/blob/develop/pyproject.toml)).

### 2.2 Wallet and signing model

Polymarket ties orders to **wallet identity** and a **signature type**. Nautilus **`PolymarketDataClientConfig`** / **`PolymarketExecClientConfig`** expose `signature_type` and `funder` ([same config](https://github.com/nautechsystems/nautilus_trader/blob/develop/nautilus_trader/adapters/polymarket/config.py)):

| `signature_type` | Role (Nautilus defaults) |
|------------------|---------------------------|
| `0` | **EOA** — you sign with a normal Polygon private key. |
| `1` | **Email / Magic proxy** — Polymarket proxy wallet; set **`funder`** to the proxy address. |
| `2` | **Browser wallet proxy (Gnosis-style)** — common for accounts created via the Polymarket UI; set **`funder`**. |

Polymarket’s **current** public docs also describe additional wallet flows (for example **deposit wallets** and **ERC-1271**). Your **`nautilus-trader` version** may or may not expose the same enum values — if you onboard through Polymarket’s newest API-only flows, **verify signature types and config fields against the Nautilus version you install** and Polymarket’s [CLOB introduction](https://docs.polymarket.com/developers/CLOB/introduction).

Environment variables (typical):

- **`POLYMARKET_PK`** — private key used for signing (treat like a production secret).
- **`POLYMARKET_FUNDER`** — public funding address when using proxy / funder flows.
- **`POLYMARKET_API_KEY`**, **`POLYMARKET_API_SECRET`**, **`POLYMARKET_PASSPHRASE`** — L2 API credentials after derivation.

### 2.3 One-time on-chain prerequisites

Before the CLOB accepts trades, collateral and approvals must line up:

1. **POL (MATIC)** on Polygon for any **on-chain** transactions **you** pay (EOA path).
2. **pUSD** balance for trading — Polymarket’s collateral token on Polygon ([upstream: pUSD](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#pusd)).
3. **Token approvals** for Polymarket contracts — upstream ships **`set_allowances.py`** (requires **`web3`** per their doc).
4. **Derive API keys** — upstream **`create_api_key.py`** from wallet credentials ([API keys section](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#api-keys)).

### 2.4 Knowing *what* to trade: instrument identity

Polymarket markets are not a single ticker string. You need:

- **`condition_id`** (market / condition)
- **Outcome `token_id`** (the ERC-1155 id for the specific YES/NO leg you trade)

Nautilus maps these to a **`BinaryOption`** and an **`InstrumentId`** via helpers such as **`get_polymarket_instrument_id(condition_id, token_id)`** (see [**`polymarket_exec_tester.py`**](https://github.com/nautechsystems/nautilus_trader/blob/develop/examples/live/polymarket/polymarket_exec_tester.py)).

**Non-sports selection:** use [Gamma](https://docs.polymarket.com/) (and Polymarket’s own UI) to filter markets by **topic** — e.g. politics, economics, crypto — and copy identifiers from an **active** market you understand. Avoid sports if that is a hard requirement.

### 2.5 Live runtime: `TradingNode` + factories

Minimal live stack:

1. **`TradingNodeConfig`** with **`PolymarketDataClientConfig`** and **`PolymarketExecClientConfig`** keyed by venue **`POLYMARKET`**.
2. **`PolymarketInstrumentProviderConfig`** — for smoke tests, prefer explicit **`load_ids`** so you do not scan the entire universe ([example](https://github.com/nautechsystems/nautilus_trader/blob/develop/examples/live/polymarket/polymarket_exec_tester.py)).
3. Register **`PolymarketLiveDataClientFactory`** and **`PolymarketLiveExecClientFactory`**, call **`node.build()`**, then **`node.run()`**.

### 2.6 Order semantics you must respect

Polymarket differs from equities or futures:

- **`LIMIT`** — quantity is **outcome share** count (base units).
- **`MARKET` BUY** — quantity is **pUSD notional**; you must set **`quote_quantity=True`** on the order or you risk wildly wrong size ([semantics](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#quantity-semantics)).
- **Stops, reduce-only, brackets** — not supported by the venue; do not model IB-style stops on the wire ([order capability](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#order-types)).

---

## 3. Step-by-step: smallest path to a simple trade

### Phase A — Prove connectivity (data first)

1. Install: **`uv pip install "nautilus_trader[polymarket]"`** (pin the same major/minor as your project policy).
2. Set credentials and **one** target **`instrument_id`** (condition + token id) for a **non-sports** market.
3. Run or adapt **`polymarket_data_tester.py`** from [**`examples/live/polymarket/`**](https://github.com/nautechsystems/nautilus_trader/tree/develop/examples/live/polymarket/) until you see **quotes or book updates** for that instrument.

### Phase B — One-time trading prep

4. Ensure **pUSD** funding and run **`set_allowances.py`** once per signing identity ([allowances](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#setting-allowances-for-polymarket-contracts)).
5. Run **`create_api_key.py`** and persist **L2** env vars ([API keys](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#api-keys)).

### Phase C — Execution smoke (tiny, intentional)

6. Copy [**`polymarket_exec_tester.py`**](https://github.com/nautechsystems/nautilus_trader/blob/develop/examples/live/polymarket/polymarket_exec_tester.py) as a template:
   - Align **`signature_type`** and **`funder`** with your wallet type.
   - Set **`reconciliation_instrument_ids`** to your test **`InstrumentId`**.
   - Start with **`ExecTester`** or replace it with your own **minimal `Strategy`** that submits **one** order class only.

7. Prefer the **least surprising** first order:
   - **Post-only limit** far from the market (low risk of immediate fill but exercises signing and REST), *or*
   - **Very small** **`MARKET`** order with **`IOC`** / **`FOK`** semantics as allowed, with **`quote_quantity=True`** on buys.

8. Confirm in logs and (if needed) Polymarket UI that **order id / fill** events match Nautilus **`OrderFilled`** handling.

---

## 4. “Paper-like” rehearsal without a paper account

If the goal is **risk reduction**, not a literal paper ledger:

- Cap **`order_qty`** / notional in strategy config (hard ceiling in code).
- Use **post-only** limits away from touch for first submissions ([post-only rules](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#execution-instructions)).
- Pick a market with **tight spreads and real liquidity** so partial fills behave predictably; still **non-sports** if required.
- Run **reconciliation** with a narrow **`reconciliation_instrument_ids`** list during testing (see exec tester).

---

## 5. Checklist summary

| Step | Done when |
|------|------------|
| Install **`[polymarket]`** extra | Imports succeed; `py-clob-client-v2` present |
| Wallet + env | `POLYMARKET_PK` / `POLYMARKET_FUNDER` / API triple set correctly |
| Collateral | pUSD balance shows usable funds for the funder |
| Allowances | `set_allowances` completed without revert |
| Instrument | Valid `(condition_id, token_id)` → `InstrumentId` for a **non-sports** market |
| Node | `TradingNode` starts; data client receives updates |
| Trade | One small limit or market order submits and reports back in Nautilus |

---

## 6. References

| Topic | Link |
|--------|------|
| Nautilus Polymarket integration (full) | [polymarket.md (develop)](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md) |
| Polymarket CLOB overview & auth | [CLOB introduction](https://docs.polymarket.com/developers/CLOB/introduction) |
| Live examples | [`examples/live/polymarket/`](https://github.com/nautechsystems/nautilus_trader/tree/develop/examples/live/polymarket/) |
| Companion note (short checklist) | [connecting_and_trading.md](connecting_and_trading.md) |
