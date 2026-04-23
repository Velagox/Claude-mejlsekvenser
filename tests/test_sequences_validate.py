from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from textwrap import dedent

import pytest

from mailseq.sequences.loader import SequenceLoadError, load_sequence
from mailseq.sequences.schema import Sequence, parse_delay


def _write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(dedent(content), encoding="utf-8")
    return path


def test_parse_delay_accepts_common_units():
    assert parse_delay("0h") == timedelta(0)
    assert parse_delay("30m") == timedelta(minutes=30)
    assert parse_delay("2d") == timedelta(days=2)
    assert parse_delay("1w") == timedelta(weeks=1)


def test_parse_delay_rejects_garbage():
    with pytest.raises(ValueError):
        parse_delay("two days")


def test_load_valid_yaml(tmp_path: Path):
    path = _write(
        tmp_path,
        "welcome.yaml",
        """
        name: welcome
        steps:
          - id: one
            delay: 0h
            subject: "Hej {{ firstName }}"
            body_text: "Body"
          - id: two
            delay: 1d
            subject: "Igen"
            body_html: "<p>Hej</p>"
        """,
    )
    seq = load_sequence(path)
    assert isinstance(seq, Sequence)
    assert seq.name == "welcome"
    assert len(seq.steps) == 2
    assert seq.steps[0].delay == timedelta(0)
    assert seq.steps[1].delay == timedelta(days=1)


def test_step_without_body_fails(tmp_path: Path):
    path = _write(
        tmp_path,
        "bad.yaml",
        """
        name: bad
        steps:
          - id: one
            delay: 0h
            subject: "Hej"
        """,
    )
    with pytest.raises(SequenceLoadError):
        load_sequence(path)


def test_duplicate_step_ids_fail(tmp_path: Path):
    path = _write(
        tmp_path,
        "dup.yaml",
        """
        name: dup
        steps:
          - id: same
            delay: 0h
            subject: a
            body_text: a
          - id: same
            delay: 1d
            subject: b
            body_text: b
        """,
    )
    with pytest.raises(SequenceLoadError):
        load_sequence(path)


def test_unknown_extension(tmp_path: Path):
    path = tmp_path / "seq.txt"
    path.write_text("name: x", encoding="utf-8")
    with pytest.raises(SequenceLoadError):
        load_sequence(path)


def test_json_loader(tmp_path: Path):
    path = tmp_path / "s.json"
    path.write_text(
        '{"name": "n", "steps": [{"id": "a", "delay": "0h", "subject": "s", "body_text": "b"}]}',
        encoding="utf-8",
    )
    seq = load_sequence(path)
    assert seq.name == "n"


def test_example_file_is_valid():
    example = Path(__file__).parent.parent / "examples" / "welcome-sequence.yaml"
    seq = load_sequence(example)
    assert seq.name == "welcome"
    assert len(seq.steps) == 3
