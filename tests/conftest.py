"""Shared fixtures and collection rules for the test suite."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from httpx import ASGITransport, AsyncClient

from app.auth.dependencies import reload_authorized_keys, verify_request
from app.camera.services.manager import CameraManager
from app.core import bootstrap, middleware
from app.core.runtime import AppRuntime, set_active_runtime
from app.core.settings import settings
from app.main import app
from app.pairing.services import credentials as pairing_credentials
from tests.fakes import build_test_runtime, make_camera_manager

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from _pytest.nodes import Item
    from fastapi import FastAPI

TEST_API_KEY = "test-api-key-12345"
_SLOW_TEST_FRAGMENTS = (
    "tests/unit/upload/test_queue.py::TestUploadQueueWorker",
    "tests/unit/media/test_thermal_governor.py::TestLifecycle",
    "tests/integration/test_main_lifespan.py",
)


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    """Register custom markers used by this repo's suite."""
    # mutmut runs many pytest sessions at once. In one shared temp root, their cleanups race
    # and crash a session after its tests pass, which mutmut counts as a kill. The pid keeps
    # each session's root apart, inside the mutants copy that `just clean` removes. tryfirst
    # sets it before the tmp_path plugin reads it.
    if "MUTANT_UNDER_TEST" in os.environ and config.option.basetemp is None:
        root = Path("pytest-tmp")
        root.mkdir(exist_ok=True)
        config.option.basetemp = root / str(os.getpid())
    config.addinivalue_line("markers", "unit: pure function/service tests with no app boot unless unavoidable")
    config.addinivalue_line("markers", "integration: ASGI app, route, or lifespan behavior tests")
    config.addinivalue_line("markers", "slow: intentionally longer lifecycle/worker tests")


def pytest_collection_modifyitems(items: list[Item]) -> None:
    """Auto-mark tests based on their file path and execution shape."""
    for item in items:
        path = str(item.fspath)
        if f"{Path('tests') / 'unit'}" in path:
            item.add_marker(pytest.mark.unit)
        if f"{Path('tests') / 'integration'}" in path:
            item.add_marker(pytest.mark.integration)
        if any(fragment in item.nodeid for fragment in _SLOW_TEST_FRAGMENTS):
            item.add_marker(pytest.mark.slow)


@pytest.fixture(autouse=True)
def _isolated_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep every test away from the real credentials file and the repo's image directory."""
    # Parallel runs (mutmut, two shells) would otherwise race on the same preview cache files.
    monkeypatch.setattr(settings, "image_path", tmp_path / "data" / "images")
    monkeypatch.setenv("HOME", str(tmp_path))
    credentials_file = tmp_path / ".config" / "r9cam" / "relay_credentials.json"
    monkeypatch.setattr(pairing_credentials, "_CREDENTIALS_FILE", credentials_file)
    monkeypatch.setattr(bootstrap, "_CREDENTIALS_FILE", credentials_file)


@pytest.fixture(autouse=True)
def _fresh_login_limiter() -> None:
    """Forget failed logins left by an earlier test or pass."""
    # mutmut runs its stats and clean passes in one process: failures counted in the first would
    # otherwise answer 429 instead of 403 in the second.
    middleware._rate_limiter._attempts.clear()


@pytest.fixture
def camera_manager() -> CameraManager:
    """Return a camera manager with a typed fake provider-neutral backend."""
    return make_camera_manager()


@pytest.fixture
def app_runtime(camera_manager: CameraManager) -> AppRuntime:
    """Return a runtime wired to the test camera manager."""
    runtime = build_test_runtime(camera_manager=camera_manager)
    runtime.runtime_state.add_authorized_api_key(TEST_API_KEY)
    reload_authorized_keys(runtime.runtime_state)
    return runtime


@pytest.fixture
def test_app(app_runtime: AppRuntime) -> Iterator[FastAPI]:
    """Attach a fresh runtime to the global FastAPI app for one test."""
    original_runtime = getattr(app.state, "runtime", None)
    original_overrides = dict(app.dependency_overrides)
    app.state.runtime = app_runtime
    set_active_runtime(app_runtime)
    app.dependency_overrides.clear()
    try:
        yield app
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)
        if original_runtime is None:
            if hasattr(app.state, "runtime"):
                delattr(app.state, "runtime")
        else:
            app.state.runtime = original_runtime
            set_active_runtime(original_runtime)
        if original_runtime is None:
            set_active_runtime(None)


@pytest.fixture
async def client(test_app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Async test client with auth override and runtime-backed dependencies."""

    async def _override_auth() -> str:
        return TEST_API_KEY

    test_app.dependency_overrides[verify_request] = _override_auth
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def unauthed_client(test_app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Async test client without auth override."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
