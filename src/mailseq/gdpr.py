from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .config import get_settings
from .providers.hubspot import Contact

_OPTOUT_FILENAME = "opt_out.txt"


def _opt_out_path() -> Path:
    return get_settings().ensure_data_dir() / _OPTOUT_FILENAME


def read_opt_out_list() -> set[str]:
    path = _opt_out_path()
    if not path.exists():
        return set()
    return {
        line.strip().lower()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }


def add_opt_out(email: str) -> None:
    path = _opt_out_path()
    existing = read_opt_out_list()
    normalized = email.strip().lower()
    if not normalized or normalized in existing:
        return
    with path.open("a", encoding="utf-8") as fh:
        fh.write(normalized + "\n")


def filter_contacts(contacts: Iterable[Contact]) -> list[Contact]:
    local_optouts = read_opt_out_list()
    out: list[Contact] = []
    for c in contacts:
        if c.opted_out:
            continue
        if c.email and c.email.lower() in local_optouts:
            continue
        out.append(c)
    return out
