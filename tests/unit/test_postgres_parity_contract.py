"""Stage 2 tests verifying PostgresPostGISRepository 25-method parity and fail-safe DB wiring."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from backend.database import get_repository
from backend.postgres_repo import PostgresPostGISRepository


def test_postgres_repository_has_full_25_method_parity() -> None:
    tree = ast.parse(Path("backend/database.py").read_text(encoding="utf-8"))
    proto_methods: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "AegisRepository":
            proto_methods = {
                m.name
                for m in node.body
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
            break

    assert len(proto_methods) == 25
    pg_methods = {
        m for m in dir(PostgresPostGISRepository) if not m.startswith("_")
    }
    missing = proto_methods - pg_methods
    assert missing == set(), f"Missing PostgresPostGISRepository methods: {missing}"


def test_production_never_falls_back_to_in_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AEGIS_ENV", "production")
    monkeypatch.delenv("AEGIS_DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="persistent database"):
        get_repository()

    monkeypatch.setenv("AEGIS_DATABASE_URL", "postgresql://user:pass@127.0.0.1:1/aegis?connect_timeout=1")
    repo = get_repository()
    assert isinstance(repo, PostgresPostGISRepository)
    with pytest.raises(RuntimeError):
        repo.list_zones()
