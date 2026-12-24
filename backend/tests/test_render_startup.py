import time
from threading import Event

from fastapi.testclient import TestClient

from app import main


def test_render_starts_serving_before_database_is_ready(monkeypatch):
    started = Event()
    release = Event()

    def initialize():
        started.set()
        assert release.wait(timeout=5)

    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setattr(main, "initialize_database", initialize)
    monkeypatch.setattr(main.mcp.session_manager, "_has_started", False)
    monkeypatch.setattr(main.app.state, "database_ready", True, raising=False)

    with TestClient(main.app) as client:
        try:
            assert started.wait(timeout=2)
            assert client.head("/").status_code == 503
            assert client.get("/health").status_code == 503
            assert client.get("/api/profile").status_code == 503
        finally:
            release.set()

        deadline = time.monotonic() + 2
        while client.head("/health").status_code != 200:
            assert time.monotonic() < deadline
            time.sleep(0.01)
        assert client.head("/").status_code == 200
        assert client.get("/health").json() == {"status": "ok"}
