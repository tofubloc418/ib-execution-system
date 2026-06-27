"""Live Polymarket runner.

Examples:
  Data-only smoke: uv run src/live/polymarket_runner.py --strategy test.polymarket_smoke --mode data
  Limit:           ... --mode limit --condition-id 0x... --token-id 8441... --quantity 5 --limit-price 0.40
  Market BUY:      ... --mode market_buy --condition-id 0x... --token-id 8441... --quantity 5
"""

from __future__ import annotations

import argparse
import importlib
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

load_dotenv()


VALID_MODES = ("data", "limit", "market_buy")
PROXY_SIGNATURE_TYPES = {1, 2}


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        print(
            f"Error: environment variable '{name}' is not set.\n"
            "Set it in your .env file or shell environment.\n"
            "See docs/prediction_markets/polymarket/setup_and_run.md for details.",
            file=sys.stderr,
        )
        sys.exit(1)
    return value


def _parse_base_args() -> tuple[argparse.Namespace, argparse.ArgumentParser]:
    parser = argparse.ArgumentParser(description="Run any strategy live against Polymarket")
    parser.add_argument(
        "--strategy",
        type=str,
        required=True,
        help="Dotted module under src.strategies (e.g. test.polymarket_smoke)",
    )
    parser.add_argument(
        "--mode",
        type=str,
        default="data",
        choices=VALID_MODES,
        help="Smoke mode: data (no orders), limit (post-only), or market_buy (quote notional)",
    )
    parser.add_argument(
        "--condition-id",
        type=str,
        default=None,
        help="Polymarket condition_id (defaults to POLYMARKET_CONDITION_ID)",
    )
    parser.add_argument(
        "--token-id",
        type=str,
        default=None,
        help="Polymarket outcome token_id (defaults to POLYMARKET_TOKEN_ID)",
    )
    parser.add_argument(
        "--signature-type",
        type=int,
        default=int(os.getenv("POLYMARKET_SIGNATURE_TYPE", "0")),
        help="Polymarket signature type (0=EOA, 1=email proxy, 2=browser proxy)",
    )
    parser.add_argument(
        "--funder",
        type=str,
        default=None,
        help="Polymarket funder address (defaults to POLYMARKET_FUNDER)",
    )
    args, _ = parser.parse_known_args()
    return args, parser


def _validate_credentials(mode: str, signature_type: int) -> None:
    _require_env("POLYMARKET_PK")
    if signature_type in PROXY_SIGNATURE_TYPES:
        _require_env("POLYMARKET_FUNDER")
    if mode != "data":
        _require_env("POLYMARKET_API_KEY")
        _require_env("POLYMARKET_API_SECRET")
        _require_env("POLYMARKET_PASSPHRASE")
    print(f"[polymarket_runner] creds ok signature_type={signature_type} mode={mode}")


def _build_provider_config(instrument_id):
    from nautilus_trader.config import InstrumentProviderConfig

    return InstrumentProviderConfig(load_ids=frozenset([str(instrument_id)]))


def _build_node_config(args, instrument_id, provider_config):
    from nautilus_trader.adapters.polymarket import (
        POLYMARKET,
        PolymarketDataClientConfig,
        PolymarketExecClientConfig,
    )
    from nautilus_trader.config import LiveExecEngineConfig, LoggingConfig, TradingNodeConfig
    from nautilus_trader.model.identifiers import TraderId

    funder = args.funder or os.getenv("POLYMARKET_FUNDER") or None

    data_config = PolymarketDataClientConfig(
        signature_type=args.signature_type,
        funder=funder,
        instrument_provider=provider_config,
    )
    exec_config = PolymarketExecClientConfig(
        signature_type=args.signature_type,
        funder=funder,
        instrument_provider=provider_config,
        generate_order_history_from_trades=False,
    )

    return TradingNodeConfig(
        trader_id=TraderId("POLY-001"),
        logging=LoggingConfig(log_level="INFO"),
        exec_engine=LiveExecEngineConfig(
            reconciliation=True,
            reconciliation_instrument_ids=[instrument_id],
            open_check_interval_secs=5.0,
        ),
        data_clients={POLYMARKET: data_config},
        exec_clients={POLYMARKET: exec_config},
        timeout_connection=20.0,
        timeout_reconciliation=10.0,
        timeout_portfolio=10.0,
        timeout_disconnection=10.0,
    )


def main() -> None:
    print("[polymarket_runner] env loaded")
    base_args, parser = _parse_base_args()
    _validate_credentials(base_args.mode, base_args.signature_type)

    try:
        module = importlib.import_module(f"src.strategies.{base_args.strategy}")
    except ModuleNotFoundError as exc:
        print(f"Error: Strategy '{base_args.strategy}' not found. {exc}", file=sys.stderr)
        sys.exit(1)

    if not hasattr(module, "STRATEGY_CLASS") or not hasattr(module, "add_strategy_args"):
        print(
            f"Error: Strategy module '{base_args.strategy}' must export "
            "STRATEGY_CLASS and add_strategy_args.",
            file=sys.stderr,
        )
        sys.exit(1)

    module.add_strategy_args(parser)
    args = parser.parse_args()

    condition_id = args.condition_id or os.getenv("POLYMARKET_CONDITION_ID")
    token_id = args.token_id or os.getenv("POLYMARKET_TOKEN_ID")
    if not condition_id or not token_id:
        print(
            "Error: condition_id and token_id are required "
            "(pass --condition-id/--token-id or set POLYMARKET_CONDITION_ID / POLYMARKET_TOKEN_ID).",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        from nautilus_trader.adapters.polymarket import (
            POLYMARKET,
            PolymarketLiveDataClientFactory,
            PolymarketLiveExecClientFactory,
        )
        from nautilus_trader.live.node import TradingNode

        from src.common.polymarket import build_instrument_id
    except ImportError as exc:
        print(
            f"Import error: {exc}\nInstall Polymarket extras with: uv sync --extra polymarket",
            file=sys.stderr,
        )
        sys.exit(1)

    instrument_id = build_instrument_id(condition_id, token_id)
    print(f"[polymarket_runner] resolved instrument_id={instrument_id}")

    provider_config = _build_provider_config(instrument_id)
    node_config = _build_node_config(args, instrument_id, provider_config)
    print(f"[polymarket_runner] node config built mode={args.mode}")

    node = TradingNode(config=node_config)
    node.add_data_client_factory(POLYMARKET, PolymarketLiveDataClientFactory)
    node.add_exec_client_factory(POLYMARKET, PolymarketLiveExecClientFactory)
    print("[polymarket_runner] factories registered")

    args.instrument_id = instrument_id
    strategy_cls = module.STRATEGY_CLASS
    strategy = strategy_cls.from_cli_args([], args)
    node.trader.add_strategy(strategy)
    print(f"[polymarket_runner] strategy attached: {args.strategy}")

    node.build()
    print(f"\nStarting Polymarket node mode={args.mode} instrument={instrument_id}")
    print("Press Ctrl+C to stop.\n")
    try:
        node.run()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            node.stop()
        finally:
            node.dispose()
        print("[polymarket_runner] node stopped")


if __name__ == "__main__":
    main()
