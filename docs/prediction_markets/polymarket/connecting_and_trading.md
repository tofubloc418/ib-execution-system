# Polymarket: connecting and trading

Polymarket integration in NautilusTrader is documented here: **[`docs/integrations/polymarket.md` (upstream develop)](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md)**. This note captures the **operational checklist** and pointers we use alongside that guide.

For a **step-by-step implementation** (non-sports markets, simple trades, and paper-trading expectations), see **[simple_trading_implementation.md](simple_trading_implementation.md)**.

## Install

Use the vendor extra so Polymarket dependencies (including the official CLOB client) resolve:

```bash
uv pip install "nautilus_trader[polymarket]"
```

PyPI/package names can change minor details by release; mirror the [**Installation** subsection](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#installation) of upstream when pinning versions inside this workspace.

## Wallets and signature types

| `signature_type` | Typical wallet | Needs `POLYMARKET_FUNDER`? |
|------------------|----------------|---------------------------|
| `0` | EOA (MetaMask-class) | Depends on custody model; upstream defaults to **0** ([table](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#signature-types)). |
| `1` | Email / Magic proxy | Yes — proxy **funder** address ([upstream](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#signature-types)). |
| `2` | Browser wallet proxy | Yes — commonly used when the trader created the Polymarket account through the UI flow ([upstream](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#signature-types)). |

The **`polymarket_exec_tester`** example configures **`signature_type=2`** to match a proxy-style browser wallet illustration ([reference script](https://github.com/nautechsystems/nautilus_trader/blob/develop/examples/live/polymarket/polymarket_exec_tester.py)).

## Funding and allowances

Trading collateral flows through **`pUSD`** ([section](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#pusd)). Missing balance or allowances surfaces as standardized CLOB errors—run **`set_allowances.py`** once per EOA as described **[here](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#setting-allowances-for-polymarket-contracts)** (requires Polygon RPC + **`web3`** as noted upstream).

## API credentials workflow

Upstream ships **`create_api_key.py`**; environment inputs and outputs (**`POLYMARKET_API_*`**) are enumerated in **[API keys](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#api-keys)**.

## Picking instruments

For minimal tests, derive **`instrument_id`** with **`get_polymarket_instrument_id(condition_id, token_id)`** as upstream examples do (`polymarket_exec_tester`). Use **`scripts/active_markets.py`** referenced in upstream to discover **`condition_id` / outcome token IDs**.

## Canonical example scripts

Located under **[`examples/live/polymarket/` in nautilus_trader](https://github.com/nautechsystems/nautilus_trader/tree/develop/examples/live/polymarket/)**:

| File | Focus |
|------|-------|
| `polymarket_exec_tester.py` | End-to-end **exec** smoke harness |
| `polymarket_data_tester.py` | Data subscriptions |
| `polymarket_slug_builder_tester.py` / `slug_builders.py` | Slug-derived instrument loading demos |

Copy patterns from **`polymarket_exec_tester.py`**, then substitute our **`Strategy`** implementation ([`TraderId`/`TradingNode` wiring](https://github.com/nautechsystems/nautilus_trader/blob/develop/examples/live/polymarket/polymarket_exec_tester.py)).

## Quantity and order-type reminders

- **Market BUY** → **quote notional (`pUSD`)** with **`quote_quantity=True`** ([semantics](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#quantity-semantics)).  
- **Limit** sizing is **conditional token** (base/share) semantics ([upstream](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md#quantity-semantics)).

## Links

- **[Polymarket CLOB API](https://docs.polymarket.com/trading/orders/overview)** (official)  
- **[Proxy wallet primer](https://docs.polymarket.com/developers/proxy-wallet)** (official)
