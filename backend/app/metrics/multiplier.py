"""Multiplicador = views do vídeo / mediana das views dos 10 vídeos anteriores do canal.

Limitação da base inicial ("total"): usa as views acumuladas hoje, tanto do vídeo quanto dos
vizinhos. Os vizinhos são anteriores e tiveram mais tempo para acumular. Quando há registro do
28º dia para o vídeo e ao menos 5 vizinhos, a base "day28" é usada no lugar.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import distinct_on

from app.db import session_scope
from app.gate import require_derived
from app.models import DerivedMetric, Video, VideoStat, utcnow

FORMULA_VERSION = "1.0"
NEIGHBORS = 10
MIN_NEIGHBORS = 5
MIN_AGE = timedelta(days=30)
MAX_AGE = timedelta(days=365)


@dataclass
class VideoRow:
    id: str
    published_at: datetime
    views: int | None
    views_day28: int | None = None
    likes: int | None = None
    comments: int | None = None
    changed: bool = False


@dataclass
class Metric:
    video_id: str
    channel_normal: float
    multiplier: float
    likes_per_k: float | None
    comments_per_k: float | None
    basis: str


def per_thousand(count: int | None, views: int | None) -> float | None:
    return None if count is None or not views else count * 1000 / views


def compute_channel(videos: list[VideoRow], now: datetime) -> list[Metric]:
    ordered = sorted(videos, key=lambda v: v.published_at)
    out = []
    for index, video in enumerate(ordered):
        age = now - video.published_at
        if video.changed or video.views is None or age < timedelta(days=28):
            continue
        previous = ordered[max(0, index - NEIGHBORS) : index]
        day28 = [v.views_day28 for v in previous if v.views_day28 is not None]
        if video.views_day28 is not None and len(day28) >= MIN_NEIGHBORS:
            value, neighbors, basis = video.views_day28, day28, "day28"
        elif MIN_AGE <= age <= MAX_AGE:
            value, neighbors, basis = video.views, [v.views for v in previous if v.views is not None], "total"
        else:
            continue
        if len(neighbors) < MIN_NEIGHBORS:
            continue
        normal = max(float(median(neighbors)), 1.0)
        out.append(
            Metric(
                video.id,
                normal,
                max(value, 1) / normal,
                per_thousand(video.likes, video.views),
                per_thousand(video.comments, video.views),
                basis,
            )
        )
    return out


def load_channel_rows(db) -> dict[str, list[VideoRow]]:
    day28 = dict(
        db.execute(select(VideoStat.video_id, VideoStat.views).where(VideoStat.day_mark == 28)).all()
    )
    latest = {
        row.video_id: row
        for row in db.execute(
            select(VideoStat.video_id, VideoStat.views, VideoStat.likes, VideoStat.comments)
            .ext(distinct_on(VideoStat.video_id))
            .order_by(VideoStat.video_id, VideoStat.collected_at.desc())
        )
    }
    channels: dict[str, list[VideoRow]] = {}
    for video in db.execute(select(Video.id, Video.channel_id, Video.published_at, Video.changed)):
        stat = latest.get(video.id)
        channels.setdefault(video.channel_id, []).append(
            VideoRow(
                video.id,
                video.published_at,
                stat.views if stat else None,
                day28.get(video.id),
                stat.likes if stat else None,
                stat.comments if stat else None,
                video.changed,
            )
        )
    return channels


def compute_all(schema: str, now: datetime | None = None) -> int:
    require_derived(schema)
    now = now or utcnow()
    with session_scope(schema) as db:
        metrics = [m for rows in load_channel_rows(db).values() for m in compute_channel(rows, now)]
        db.execute(delete(DerivedMetric))
        db.add_all(DerivedMetric(**vars(m), formula_version=FORMULA_VERSION) for m in metrics)
    return len(metrics)
