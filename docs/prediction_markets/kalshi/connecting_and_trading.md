# Kalshi: connecting and trading (with NautilusTrader context)

**Kalshi** is a regulated U.S.-style event-contract exchange with publicly documented HTTPS and WebSocket APIs. See **[Kalshi docs](https://docs.kalshi.com/)** (authentication, order entry, sandbox).

## Relation to NautilusTrader

**Upstream NautilusTrader does not ship a Kalshi live adapter.** The practical integration options remain:

| Approach | Effort | Notes |
|----------|--------|-------|
| **Custom Nautilus adapter** | Highest | Mirrors Polymarket-style `Live*` clients plus instrument definitions acceptable to strategies. Requires ongoing maintenance alongside Nautilus API changes. |
| **Standalone Kalshi client + bridge** | Medium | Separate process or module posts orders/listens fills; reconcile into research DB or a minimal event bus—not a first-class TradingNode pathway. |
| **Third-party/community adapter** | Variable | Vet license compatibility, pinning, and staleness versus your `nautilus-trader` version. Official Polymarket support remains the safest PyPI-aligned path. |

Whenever Kalshi connectivity matures inside this repo, expand this folder with Kalshi-specific runbooks (**API keys, rate limits, market tickers `SERIES`/event codes, sandbox vs prod**).

## Links

| Resource | URL |
|----------|-----|
| Kalshi developer documentation | [https://docs.kalshi.com/](https://docs.kalshi.com/) |

Cross-read: **[`../nautilus_trader_predictions.md`](../nautilus_trader_predictions.md)** for prediction-market specifics Nautilus already covers (**Polymarket only** today).
