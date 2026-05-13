"""Live paper trading via Interactive Brokers.

Examples:
  Stock:  uv run src/live/runner.py --strategy test.test_strategy --ticker AAPL --use-standalone ...
  After hours (futures, ~24h): add --ticker MES --venue CME --volume 1
  FX (Sun–Fri): add --ticker EUR/USD --venue IDEALPRO --volume 10000
See docs/docker_ib_setup.md.
"""

import argparse
import importlib
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

load_dotenv()


def _parse_base_args() -> tuple[argparse.Namespace, argparse.ArgumentParser]:
    parser = argparse.ArgumentParser(
        description="Run any strategy in paper trading mode via Interactive Brokers"
    )
    parser.add_argument(
        "--strategy",
        type=str,
        required=True,
        help="Dotted module under src.strategies (e.g. test.test_strategy, local.my_algo)",
    )
    parser.add_argument(
        "--ticker",
        type=str,
        default="AAPL",
        help="Symbol: stock (AAPL), future root (MES), or FX pair (EUR/USD)",
    )
    parser.add_argument(
        "--venue",
        type=str,
        default="NASDAQ",
        help="Nautilus venue / IB routing: NASDAQ (stocks), CME (futures), IDEALPRO (FX). Example after-hours: --ticker MES --venue CME",
    )
    parser.add_argument(
        "--use-standalone",
        action="store_true",
        help="Connect to an already-running IB Gateway or TWS instead of launching a Docker container",
    )
    parser.add_argument(
        "--ibg-host",
        type=str,
        default="127.0.0.1",
        help="IB Gateway host when using --use-standalone (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--ibg-port",
        type=int,
        default=4002,
        help="IB Gateway port when using --use-standalone (default: 4002 = IB Gateway paper)",
    )
    parser.add_argument(
        "--client-id",
        type=int,
        default=1,
        help="IB API client ID (default: 1)",
    )
    args, _ = parser.parse_known_args()
    return args, parser


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        print(
            f"Error: environment variable '{name}' is not set.\n"
            "Set it in your .env file or shell environment.\n"
            "See docs/docker_ib_setup.md for details.",
            file=sys.stderr,
        )
        sys.exit(1)
    return value


def main() -> None:
    base_args, parser = _parse_base_args()

    try:
        module = importlib.import_module(f"src.strategies.{base_args.strategy}")
    except ModuleNotFoundError as e:
        print(f"Error: Strategy '{base_args.strategy}' not found. {e}", file=sys.stderr)
        sys.exit(1)

    if not hasattr(module, "add_strategy_args") or not hasattr(module, "STRATEGY_CLASS"):
        print(
            f"Error: Strategy module '{base_args.strategy}' must export add_strategy_args and STRATEGY_CLASS.",
            file=sys.stderr,
        )
        sys.exit(1)

    module.add_strategy_args(parser)
    args = parser.parse_args()

    try:
        from nautilus_trader.adapters.interactive_brokers.config import (
            DockerizedIBGatewayConfig,
            InteractiveBrokersDataClientConfig,
            InteractiveBrokersExecClientConfig,
            InteractiveBrokersInstrumentProviderConfig,
        )
        from nautilus_trader.adapters.interactive_brokers.factories import (
            InteractiveBrokersLiveDataClientFactory,
            InteractiveBrokersLiveExecClientFactory,
        )
        from nautilus_trader.config import TradingNodeConfig
        from nautilus_trader.live.config import RoutingConfig
        from nautilus_trader.live.node import TradingNode
    except ImportError as exc:
        print(
            f"Import error: {exc}\n"
            "Install live extras with:  uv sync --extra live",
            file=sys.stderr,
        )
        sys.exit(1)

    account_id = _require_env("TWS_ACCOUNT")

    instrument_id_str = f"{args.ticker}.{args.venue}"
    instrument_provider_config = InteractiveBrokersInstrumentProviderConfig(
        load_ids=frozenset([instrument_id_str]),
    )
    routing_config = RoutingConfig(
        default=True,
        venues=frozenset([args.venue]),
    )

    if args.use_standalone:
        data_client_config = InteractiveBrokersDataClientConfig(
            routing=routing_config,
            ibg_host=args.ibg_host,
            ibg_port=args.ibg_port,
            ibg_client_id=args.client_id,
            instrument_provider=instrument_provider_config,
        )
        exec_client_config = InteractiveBrokersExecClientConfig(
            routing=routing_config,
            instrument_provider=instrument_provider_config,
            ibg_host=args.ibg_host,
            ibg_port=args.ibg_port,
            ibg_client_id=args.client_id,
            account_id=account_id,
        )
    else:
        username = os.getenv("TWS_USERNAME") or os.getenv("TWS_USERID")
        if not username:
            print(
                "Error: set TWS_USERNAME or TWS_USERID in .env (the Docker image uses TWS_USERID).",
                file=sys.stderr,
            )
            sys.exit(1)
        password = _require_env("TWS_PASSWORD")
        gateway_config = DockerizedIBGatewayConfig(
            username=username,
            password=password,
            trading_mode="paper",
            read_only_api=False,
            timeout=300,
        )
        data_client_config = InteractiveBrokersDataClientConfig(
            routing=routing_config,
            dockerized_gateway=gateway_config,
            ibg_client_id=args.client_id,
            instrument_provider=instrument_provider_config,
        )
        exec_client_config = InteractiveBrokersExecClientConfig(
            routing=routing_config,
            instrument_provider=instrument_provider_config,
            dockerized_gateway=gateway_config,
            ibg_client_id=args.client_id,
            account_id=account_id,
        )

    node_config = TradingNodeConfig(
        trader_id="PAPER-001",
        data_clients={"InteractiveBrokers": data_client_config},
        exec_clients={"InteractiveBrokers": exec_client_config},
        timeout_connection=60.0,
        timeout_reconciliation=30.0,
        timeout_portfolio=30.0,
        timeout_disconnection=10.0,
    )

    node = TradingNode(config=node_config)
    node.add_data_client_factory("InteractiveBrokers", InteractiveBrokersLiveDataClientFactory)
    node.add_exec_client_factory("InteractiveBrokers", InteractiveBrokersLiveExecClientFactory)

    strategy_cls = module.STRATEGY_CLASS
    strategy = strategy_cls.from_cli_args([], args)
    node.trader.add_strategy(strategy)

    node.build()

    print(f"\nStarting paper trading: strategy={args.strategy} instrument={instrument_id_str}")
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


if __name__ == "__main__":
    main()
