"""Patch IBContractDetails for newer ibapi ContractDetails fields.

ibapi added ``minAlgoSize``, ``lastPricePrecision``, ``lastSizePrecision``, and
event-contract string fields on ``ContractDetails``. Nautilus builds
``IBContractDetails(**details.__dict__)`` in ``providers._process_contract_details``,
which raises ``TypeError: Unexpected keyword argument 'minAlgoSize'`` if the
model is behind the wire object.

Applied automatically by ``make setup``. Manual invocation:

    uv run patches/patch_nautilus_ib_contract_details.py

Or re-run every patch in the folder:

    make patch-nautilus-ib
"""

from __future__ import annotations

import sys
from pathlib import Path


MARKER = "minAlgoSize: Decimal = UNSET_DECIMAL  # patched ibapi ContractDetails"

BLOCK_A_OLD = """    suggestedSizeIncrement: Decimal = UNSET_DECIMAL

    # BOND values"""

BLOCK_A_NEW = """    suggestedSizeIncrement: Decimal = UNSET_DECIMAL
    minAlgoSize: Decimal = UNSET_DECIMAL  # patched ibapi ContractDetails
    lastPricePrecision: Decimal = UNSET_DECIMAL
    lastSizePrecision: Decimal = UNSET_DECIMAL

    # BOND values"""

BLOCK_B_OLD = """    fundAssetType: FundAssetType = FundAssetType.NoneItem
    ineligibilityReasonList: list = None


def dict_to_contract_details(dict_details: dict) -> IBContractDetails:"""

BLOCK_B_NEW = """    fundAssetType: FundAssetType = FundAssetType.NoneItem
    ineligibilityReasonList: list = None
    eventContract1: str = ""
    eventContractDescription1: str = ""
    eventContractDescription2: str = ""


def dict_to_contract_details(dict_details: dict) -> IBContractDetails:"""

DEC_OLD = '    decimal_fields = ["minSize", "sizeIncrement", "suggestedSizeIncrement"]'
DEC_NEW = '    decimal_fields = ["minSize", "sizeIncrement", "suggestedSizeIncrement", "minAlgoSize", "lastPricePrecision", "lastSizePrecision"]'


def main() -> int:
    try:
        import nautilus_trader as nt
    except ImportError:
        print("nautilus_trader is not installed. Run: uv sync [--extra live]", file=sys.stderr)
        return 1

    path = (
        Path(nt.__file__).resolve().parent
        / "adapters"
        / "interactive_brokers"
        / "common.py"
    )
    if not path.is_file():
        print(f"Expected file missing: {path}", file=sys.stderr)
        return 1

    text = path.read_text(encoding="utf-8")
    if MARKER in text:
        if DEC_OLD in text:
            text = text.replace(DEC_OLD, DEC_NEW, 1)
            path.write_text(text, encoding="utf-8")
            print(f"Updated decimal_fields in {path}")
        else:
            print(f"Already patched: {path}")
        return 0

    changes = 0
    if BLOCK_A_OLD not in text:
        print(f"Block A not found (upstream may have changed): {path}", file=sys.stderr)
        return 1
    text = text.replace(BLOCK_A_OLD, BLOCK_A_NEW, 1)
    changes += 1

    if BLOCK_B_OLD not in text:
        print(f"Block B not found: {path}", file=sys.stderr)
        return 1
    text = text.replace(BLOCK_B_OLD, BLOCK_B_NEW, 1)
    changes += 1

    if DEC_OLD in text:
        text = text.replace(DEC_OLD, DEC_NEW, 1)
        changes += 1

    path.write_text(text, encoding="utf-8")
    print(f"Patched ({changes} edits): {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
