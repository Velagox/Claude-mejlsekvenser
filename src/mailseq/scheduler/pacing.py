from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, time, timedelta


@dataclass
class PacingPolicy:
    """Fördelar utskick i tiden så Gmail inte flaggar kontot som spam.

    - min_seconds / max_seconds: intervallet mellan två utskick (jitter ingår).
    - business_hours: om True sprids utskick mellan start_hour och end_hour.
    - start_hour / end_hour: lokala timmar där utskick får ske (24h-format).
    """

    min_seconds: int = 45
    max_seconds: int = 150
    business_hours: bool = True
    start_hour: int = 9
    end_hour: int = 17

    def schedule(self, count: int, *, start: datetime) -> list[datetime]:
        rng = random.Random()
        out: list[datetime] = []
        cursor = self._advance_to_business_hours(start)
        for _ in range(count):
            out.append(cursor)
            gap = rng.randint(self.min_seconds, self.max_seconds)
            cursor = self._advance_to_business_hours(cursor + timedelta(seconds=gap))
        return out

    def _advance_to_business_hours(self, ts: datetime) -> datetime:
        if not self.business_hours:
            return ts
        local = ts.astimezone() if ts.tzinfo else ts
        start_t = time(self.start_hour, 0)
        end_t = time(self.end_hour, 0)
        current_t = local.time()
        if current_t < start_t:
            shifted = local.replace(hour=self.start_hour, minute=0, second=0, microsecond=0)
        elif current_t >= end_t:
            next_day = local.date() + timedelta(days=1)
            shifted = datetime.combine(next_day, start_t, tzinfo=local.tzinfo)
        else:
            shifted = local
        if ts.tzinfo:
            return shifted.astimezone(ts.tzinfo)
        return shifted.replace(tzinfo=None)
