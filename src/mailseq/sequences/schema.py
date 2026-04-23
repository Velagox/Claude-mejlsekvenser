from __future__ import annotations

import re
from datetime import timedelta

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_DURATION_RE = re.compile(r"^\s*(\d+)\s*([smhdw])\s*$", re.IGNORECASE)
_UNIT_SECONDS = {
    "s": 1,
    "m": 60,
    "h": 3600,
    "d": 86400,
    "w": 604800,
}


def parse_delay(value: str | int | float | timedelta) -> timedelta:
    if isinstance(value, timedelta):
        return value
    if isinstance(value, (int, float)):
        return timedelta(seconds=float(value))
    if not isinstance(value, str):
        raise TypeError(f"Fördröjning måste vara sträng eller tal, fick {type(value).__name__}")
    s = value.strip()
    if not s:
        return timedelta(0)
    match = _DURATION_RE.match(s)
    if not match:
        raise ValueError(
            f"Okänt fördröjningsformat: '{value}'. "
            "Använd t.ex. '0h', '30m', '2d', '1w'."
        )
    amount = int(match.group(1))
    unit = match.group(2).lower()
    return timedelta(seconds=amount * _UNIT_SECONDS[unit])


class StopConditions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    on_reply: bool = True
    on_unsubscribe: bool = True
    on_bounce: bool = True


class SequenceStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1, description="Unikt id för steget inom sekvensen.")
    delay: timedelta = Field(..., description="Fördröjning sedan föregående steg.")
    subject: str = Field(..., min_length=1)
    body_text: str | None = None
    body_html: str | None = None

    @field_validator("delay", mode="before")
    @classmethod
    def _coerce_delay(cls, v: object) -> timedelta:
        return parse_delay(v)  # type: ignore[arg-type]

    @model_validator(mode="after")
    def _require_body(self) -> "SequenceStep":
        if not self.body_text and not self.body_html:
            raise ValueError(f"Steg '{self.id}' saknar både body_text och body_html.")
        return self


class Sequence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    description: str | None = None
    from_address: str | None = Field(
        default=None,
        description="Överstyr GMAIL_FROM_ADDRESS för denna sekvens.",
    )
    stop_on_reply: bool = True
    stop: StopConditions = Field(default_factory=StopConditions)
    steps: list[SequenceStep] = Field(..., min_length=1)

    @model_validator(mode="after")
    def _unique_step_ids(self) -> "Sequence":
        ids = [s.id for s in self.steps]
        dups = {i for i in ids if ids.count(i) > 1}
        if dups:
            raise ValueError(f"Sekvens '{self.name}' har dubbletta steg-id: {sorted(dups)}")
        return self

    def effective_stop(self) -> StopConditions:
        merged = self.stop.model_copy()
        if not self.stop_on_reply:
            merged.on_reply = False
        return merged
