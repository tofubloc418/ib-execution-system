# Strategies

Runners load a **dotted Python module** under `src.strategies`: `--strategy PACKAGE.MODULE` (or a single top-level module name with no dots).

| Location | Role | Example `--strategy` |
|----------|------|----------------------|
| `src/strategies/*.py` | Committed production strategies | module name = basename without `.py` |
| `src/strategies/test/` | Smoke / harness strategies only | `test.test_strategy` |
| `src/strategies/local/` | Your private modules (not committed; see `src/strategies/local/README.md`) | `local.my_algo` |

Each module must export `STRATEGY_CLASS`, `add_strategy_args`, and implement `from_cli_args` on the strategy class.

Shared code lives in **`src/common/`** (`instrument`, `order_helpers`, `position_tracker`, `type_utils`).

## Documentation layout (this folder)

| Path | In git | Purpose |
|------|--------|---------|
| `test/` | no | Notes for `src/strategies/test/*` — add `docs/strategies/test/*.md` locally; directory is gitignored |
| [local/README.md](local/README.md) | yes | Private doc tree; optional deep-dives for any strategy (including repo modules) live as `local/*.md` and are not committed |

Run backtests: [../how_to_run.md](../how_to_run.md).
