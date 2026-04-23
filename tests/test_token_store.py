from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import Fernet

import mailseq.config as config_mod
from mailseq.auth.token_store import TokenStore, TokenStoreError


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TokenStore:
    key = Fernet.generate_key().decode("utf-8")
    monkeypatch.setenv("MAILSEQ_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MAILSEQ_MASTER_KEY", key)
    config_mod.reset_settings_for_tests()
    return TokenStore()


def test_roundtrip(store: TokenStore):
    store.set("gmail:a@example.com", {"token": "secret", "scopes": ["x"]})
    got = store.get("gmail:a@example.com")
    assert got == {"token": "secret", "scopes": ["x"]}


def test_delete(store: TokenStore):
    store.set("k", {"a": 1})
    store.delete("k")
    assert store.get("k") is None


def test_keys(store: TokenStore):
    store.set("one", {"v": 1})
    store.set("two", {"v": 2})
    assert set(store.keys()) == {"one", "two"}


def test_corrupt_file_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    key = Fernet.generate_key().decode("utf-8")
    monkeypatch.setenv("MAILSEQ_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MAILSEQ_MASTER_KEY", key)
    config_mod.reset_settings_for_tests()
    store = TokenStore()
    store.set("k", {"v": 1})

    other_key = Fernet.generate_key().decode("utf-8")
    monkeypatch.setenv("MAILSEQ_MASTER_KEY", other_key)
    config_mod.reset_settings_for_tests()
    store2 = TokenStore()
    with pytest.raises(TokenStoreError):
        store2.get("k")
