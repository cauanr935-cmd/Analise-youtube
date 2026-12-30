from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.config import get_settings
from app.db import session_scope
from app.gate import REAL
from app.models import QuotaLog

PACIFIC = ZoneInfo("America/Los_Angeles")


class QuotaExceeded(RuntimeError):
    pass


def pacific_today(now: datetime | None = None) -> date:
    return (now or datetime.now(PACIFIC)).astimezone(PACIFIC).date()


def bucket_for(method: str) -> str:
    return "search" if method == "search.list" else "general"


def limit_for(bucket: str) -> int:
    s = get_settings()
    return s.quota_search_limit if bucket == "search" else s.quota_general_limit


def used_today(bucket: str) -> int:
    with session_scope(REAL) as db:
        return db.scalar(
            select(func.coalesce(func.sum(QuotaLog.units), 0)).where(
                QuotaLog.day == pacific_today(), QuotaLog.bucket == bucket
            )
        )


def spend(method: str, units: int = 1) -> None:
    """Registra antes da chamada: requisições que falham também consomem cota."""
    bucket = bucket_for(method)
    ceiling = int(limit_for(bucket) * get_settings().quota_stop_ratio)
    if used_today(bucket) + units > ceiling:
        raise QuotaExceeded(f"Cota '{bucket}' chegou a {ceiling} (90%). Retome após a meia-noite do Pacífico.")
    with session_scope(REAL) as db:
        db.add(QuotaLog(day=pacific_today(), bucket=bucket, method=method, units=units))
