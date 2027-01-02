"""Pytest configuration for tests/agents/tests_rag: skip @pytest.mark.slow and @pytest.mark.api by default."""
from __future__ import annotations

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-slow",
        action="store_true",
        default=False,
        help="Run slow tests that load real local embedding models.",
    )
    parser.addoption(
        "--run-api",
        action="store_true",
        default=False,
        help="Run opt-in tests that call the live DeepInfra embedding API.",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "slow: marks tests that load real local ML models")
    config.addinivalue_line("markers", "api: marks opt-in tests that call the live DeepInfra API")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if not config.getoption("--run-slow"):
        skip_slow = pytest.mark.skip(reason="slow test skipped by default (pass --run-slow)")
        for item in items:
            if "slow" in item.keywords:
                item.add_marker(skip_slow)
    if not config.getoption("--run-api"):
        skip_api = pytest.mark.skip(reason="api test skipped by default (pass --run-api)")
        for item in items:
            if "api" in item.keywords:
                item.add_marker(skip_api)
