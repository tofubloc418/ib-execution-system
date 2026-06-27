# Prediction markets documentation

Operational and integration notes for **Polymarket** and **Kalshi** alongside this repository’s [NautilusTrader](https://nautilustrader.io/)–based stack.

## Layout

| Path | Contents |
|------|----------|
| [nautilus_trader_predictions.md](nautilus_trader_predictions.md) | What NautilusTrader ships for prediction markets, platform viability (Polymarket vs Kalshi), and what we must build for smoke trades |
| [polymarket/connecting_and_trading.md](polymarket/connecting_and_trading.md) | Polymarket-only: wallets, API keys, funding (pUSD), links to upstream scripts and examples |
| [polymarket/simple_trading_implementation.md](polymarket/simple_trading_implementation.md) | End-to-end steps for simple live trades (non-sports), “paper” alternatives, and safety checklist |
| [polymarket/setup_and_run.md](polymarket/setup_and_run.md) | In-repo runner: install, env vars, commands, logs to watch, troubleshooting |
| [kalshi/connecting_and_trading.md](kalshi/connecting_and_trading.md) | Kalshi-only: regulated exchange API, sandbox, and how it relates (or does not relate) to NautilusTrader today |

Upstream Polymarket integration guide used as reference: [`nautechsystems/nautilus_trader` — `docs/integrations/polymarket.md`](https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/polymarket.md).
