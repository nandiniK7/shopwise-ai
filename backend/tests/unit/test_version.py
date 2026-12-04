"""The version reported by /health must match pyproject.toml."""

import tomllib
from pathlib import Path

from app import __version__


def test_version_matches_pyproject() -> None:
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    assert tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"] == __version__
