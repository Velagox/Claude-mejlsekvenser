from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from ..config import get_settings
from ..logging import get_logger

log = get_logger(__name__)

_KEYRING_SERVICE = "mailseq"
_KEYRING_USER = "master_key"


class TokenStoreError(Exception):
    pass


def _load_master_key() -> bytes:
    settings = get_settings()
    if settings.master_key:
        return settings.master_key.encode("utf-8")

    try:
        import keyring  # type: ignore

        existing = keyring.get_password(_KEYRING_SERVICE, _KEYRING_USER)
        if existing:
            return existing.encode("utf-8")
        new_key = Fernet.generate_key()
        keyring.set_password(_KEYRING_SERVICE, _KEYRING_USER, new_key.decode("utf-8"))
        log.info("Genererade ny Fernet-masternyckel och sparade i OS-keyring.")
        return new_key
    except Exception:
        pass

    key_file = settings.ensure_data_dir() / "master.key"
    if key_file.exists():
        return key_file.read_bytes().strip()
    new_key = Fernet.generate_key()
    key_file.write_bytes(new_key)
    os.chmod(key_file, 0o600)
    log.warning(
        "Keyring otillgänglig – sparade masternyckel i %s (läge 600). "
        "För produktionsanvändning, sätt MAILSEQ_MASTER_KEY eller installera 'keyring'.",
        key_file,
    )
    return new_key


class TokenStore:
    def __init__(self, path: Path | None = None) -> None:
        settings = get_settings()
        self._path = path or settings.tokens_path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._fernet = Fernet(_load_master_key())

    def _read_all(self) -> dict[str, Any]:
        if not self._path.exists():
            return {}
        raw = self._path.read_bytes()
        if not raw:
            return {}
        try:
            decrypted = self._fernet.decrypt(raw)
        except InvalidToken as exc:
            raise TokenStoreError(
                f"Kunde inte dekryptera {self._path}. Masternyckeln kan ha ändrats."
            ) from exc
        return json.loads(decrypted.decode("utf-8"))

    def _write_all(self, data: dict[str, Any]) -> None:
        encrypted = self._fernet.encrypt(json.dumps(data).encode("utf-8"))
        self._path.write_bytes(encrypted)
        os.chmod(self._path, 0o600)

    def get(self, key: str) -> dict[str, Any] | None:
        return self._read_all().get(key)

    def set(self, key: str, value: dict[str, Any]) -> None:
        data = self._read_all()
        data[key] = value
        self._write_all(data)

    def delete(self, key: str) -> None:
        data = self._read_all()
        if key in data:
            del data[key]
            self._write_all(data)

    def keys(self) -> list[str]:
        return list(self._read_all().keys())
