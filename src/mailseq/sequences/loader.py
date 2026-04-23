from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import yaml
from pydantic import ValidationError

from .schema import Sequence


class SequenceLoadError(Exception):
    pass


def _raw_load(path: Path) -> dict:
    suffix = path.suffix.lower()
    text = path.read_text(encoding="utf-8")
    if suffix in {".yaml", ".yml"}:
        data = yaml.safe_load(text)
    elif suffix == ".json":
        data = json.loads(text)
    else:
        raise SequenceLoadError(
            f"Okänt filformat för sekvens: {path.suffix} (förväntar .yaml, .yml eller .json)"
        )
    if not isinstance(data, dict):
        raise SequenceLoadError(f"Sekvensfilen {path} måste innehålla ett objekt på toppnivå.")
    return data


def load_sequence(path: Path) -> Sequence:
    raw = _raw_load(path)
    try:
        return Sequence.model_validate(raw)
    except ValidationError as exc:
        raise SequenceLoadError(f"Valideringsfel i {path}:\n{exc}") from exc


def _candidate_paths(name_or_path: str, directory: Path) -> Iterable[Path]:
    as_path = Path(name_or_path)
    if as_path.exists():
        yield as_path
        return
    for suffix in (".yaml", ".yml", ".json"):
        candidate = directory / f"{name_or_path}{suffix}"
        if candidate.exists():
            yield candidate


def load_sequence_by_name(name_or_path: str, directory: Path = Path("./sequences")) -> Sequence:
    for candidate in _candidate_paths(name_or_path, directory):
        return load_sequence(candidate)
    raise SequenceLoadError(
        f"Hittade ingen sekvens '{name_or_path}' i {directory} eller som direkt filnamn."
    )


def discover_sequences(directory: Path) -> list[tuple[Path, Sequence]]:
    search_dirs: list[Path] = []
    if directory.exists() and directory.is_dir():
        search_dirs.append(directory)
    search_dirs.append(Path.cwd())

    seen: set[Path] = set()
    found: list[tuple[Path, Sequence]] = []
    for d in search_dirs:
        for pattern in ("*.yaml", "*.yml", "*.json"):
            for path in sorted(d.glob(pattern)):
                resolved = path.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                try:
                    seq = load_sequence(path)
                except SequenceLoadError:
                    continue
                found.append((path, seq))
    return found
