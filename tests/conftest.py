"""Shared pytest fixtures.

All tests mock hardware/admin at the adapter boundary — no real hardware is
touched. Integration tests live in tests/integration/ and are skipped by
default (see pytest_collection_modifyitems).
"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

import pytest

# Ensure src/ is importable even without `pip install -e .` (bare `pytest`)
_SRC = Path(__file__).parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))


@pytest.fixture(autouse=True)
def block_windows_elevation(monkeypatch: pytest.MonkeyPatch) -> None:
    if sys.platform == "win32":
        def unexpected_shell_execute(*args: object) -> None:
            pytest.fail(f"Unit tests must stub the Windows shell call: {args[1]!r}")

        monkeypatch.setattr(ctypes.windll.shell32, "ShellExecuteW", unexpected_shell_execute)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Auto-skip integration / hardware-gated tests unless explicitly opted in."""
    skip_hw = pytest.mark.skip(
        reason="hardware/admin test — set WGO_RUN_INTEGRATION=1 to run"
    )
    wants_integration = os.getenv("WGO_RUN_INTEGRATION", "0") == "1"
    if not wants_integration:
        for item in items:
            if "integration" in item.keywords or "requires_nvidia" in item.keywords:
                item.add_marker(skip_hw)
