"""Tests for the production server entry point."""

import sys

import pytest

from app import __main__ as entrypoint


@pytest.mark.parametrize(("configured_port", "expected_port"), [(None, 8000), ("10000", 10000)])
def test_default_server_port_uses_platform_port(
    monkeypatch: pytest.MonkeyPatch,
    configured_port: str | None,
    expected_port: int,
) -> None:
    monkeypatch.delenv("PORT", raising=False)
    if configured_port is not None:
        monkeypatch.setenv("PORT", configured_port)
    monkeypatch.setattr(sys, "argv", ["app"])
    run_options: dict[str, object] = {}
    monkeypatch.setattr(
        entrypoint.uvicorn, "run", lambda *args, **kwargs: run_options.update(kwargs)
    )

    entrypoint.main()

    assert run_options["port"] == expected_port
    assert run_options["host"] == "127.0.0.1"
    assert run_options["proxy_headers"] is False
