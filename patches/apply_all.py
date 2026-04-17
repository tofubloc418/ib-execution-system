"""Apply every patch in this folder.

Runs each ``patch_*`` module's ``main()`` sequentially. All patches are
idempotent (they detect a marker and no-op if already applied), so this is
safe to run after every ``uv sync``.

Invoked automatically by ``make setup``; can also be run directly:

    uv run patches/apply_all.py

Exit code is the first non-zero ``main()`` return, or 0 if everything succeeds
(or is already patched).
"""

from __future__ import annotations

import importlib
import pkgutil
import sys
from pathlib import Path


def _discover_patch_modules() -> list[str]:
    pkg_dir = Path(__file__).resolve().parent
    names = [
        name
        for _, name, is_pkg in pkgutil.iter_modules([str(pkg_dir)])
        if not is_pkg and name.startswith("patch_")
    ]
    return sorted(names)


def main() -> int:
    pkg_dir = Path(__file__).resolve().parent
    if str(pkg_dir.parent) not in sys.path:
        sys.path.insert(0, str(pkg_dir.parent))

    modules = _discover_patch_modules()
    if not modules:
        print("No patches to apply.")
        return 0

    print(f"Applying {len(modules)} patch(es) from {pkg_dir}")
    first_failure = 0
    for name in modules:
        mod = importlib.import_module(f"patches.{name}")
        print(f"--- {name} ---")
        rc = int(mod.main())
        if rc != 0 and first_failure == 0:
            first_failure = rc
    return first_failure


if __name__ == "__main__":
    raise SystemExit(main())
