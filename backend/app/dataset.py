"""Uma linha por vídeo com contexto, atributos e multiplicador."""

import math

import numpy as np
from sqlalchemy import select

from app.db import session_scope
from app.gate import require_derived
from app.models import Channel, DerivedMetric, ThumbFeatures, TitleFeatures, Video

SIZE_BANDS = ((10_000, "até 10 mil"), (100_000, "10 a 100 mil"), (1_000_000, "100 mil a 1 milhão"))


def size_band(subscribers: int | None) -> str:
    if subscribers is None:
        return "oculto"
    return next((name for limit, name in SIZE_BANDS if subscribers < limit), "acima de 1 milhão")


def context_features(subscribers, duration_s, category_id, published_at, niche, language) -> dict:
    """niche e language ficam como texto; o modelo codifica na hora."""
    return {
        "subscribers_log": math.log10(subscribers + 1) if subscribers is not None else float("nan"),
        "duration_s": duration_s,
        "category": int(category_id) if category_id else -1,
        "weekday": published_at.weekday(),
        "hour": published_at.hour,
        "niche": niche or "",
        "language": language or "",
    }


def load_rows(schema: str, with_embeddings: bool = False) -> list[dict]:
    require_derived(schema)
    columns = [Video, Channel, DerivedMetric, ThumbFeatures.features, TitleFeatures.features]
    if with_embeddings:
        columns.append(ThumbFeatures.embedding)
    query = (
        select(*columns)
        .join(Channel, Video.channel_id == Channel.id)
        .join(DerivedMetric, DerivedMetric.video_id == Video.id)
        .join(ThumbFeatures, ThumbFeatures.video_id == Video.id)
        .join(TitleFeatures, TitleFeatures.video_id == Video.id)
        .where(Video.changed.is_(False))
        .order_by(Video.published_at, Video.id)
    )
    rows = []
    with session_scope(schema) as db:
        for record in db.execute(query):
            video, channel, metric, thumb, title = record[:5]
            row = context_features(
                channel.subscribers, video.duration_s, video.category_id,
                video.published_at, channel.niche, channel.language,
            )
            row |= thumb | title
            row |= {
                "video_id": video.id,
                "age_days": (video.fetched_at - video.published_at).days,
                "channel_id": channel.id,
                "published_at": video.published_at,
                "size_band": size_band(channel.subscribers),
                "title": video.title,
                "thumbnail_url": video.thumbnail_url,
                "multiplier": metric.multiplier,
                "log_multiplier": math.log(metric.multiplier),
            }
            if with_embeddings:
                row["embedding"] = None if record[5] is None else np.asarray(record[5], dtype=np.float32)
            rows.append(row)
    return rows
