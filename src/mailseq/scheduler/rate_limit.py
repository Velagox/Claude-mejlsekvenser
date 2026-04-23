from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from sqlalchemy import and_

from ..models import JobStatus, SendLog, session_scope


@dataclass
class DailyQuota:
    limit: int

    def remaining(self, *, today: date | None = None) -> int:
        today = today or datetime.now(timezone.utc).date()
        start = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc)
        end = datetime.combine(today, datetime.max.time(), tzinfo=timezone.utc)
        with session_scope() as sess:
            count = (
                sess.query(SendLog)
                .filter(
                    and_(
                        SendLog.created_at >= start,
                        SendLog.created_at <= end,
                        SendLog.status == JobStatus.SENT,
                    )
                )
                .count()
            )
        return max(self.limit - count, 0)

    def can_send(self) -> bool:
        return self.remaining() > 0
