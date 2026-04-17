"""Monkey-patches applied to third-party packages in the project venv.

Each ``patch_*`` module is idempotent and is orchestrated by ``apply_all.py``.
These run automatically as part of ``make setup`` so a fresh clone + sync
produces a working environment in one step.
"""
