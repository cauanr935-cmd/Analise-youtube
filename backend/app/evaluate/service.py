import itertools
import math
from datetime import datetime

from sqlalchemy import select

from app.dataset import context_features
from app.db import session_scope
from app.evaluate import phrases
from app.features import extractor
from app.features.schema import CONTEXT_KEYS
from app.gate import require_derived
from app.metrics.multiplier import MIN_NEIGHBORS, NEIGHBORS, load_channel_rows
from app.model.predictor import load_predictor
from app.model.scoring import view_steps
from app.models import Channel, DerivedMetric, ThumbFeatures, Video, utcnow

NOTICE = "Estimativa própria, não é dado do YouTube"


def br(value: int) -> str:
    return f"{value:,}".replace(",", ".")


class EvaluationError(ValueError):
    pass


def channel_context(schema: str, channel_id: str) -> tuple[float, dict]:
    from statistics import median

    with session_scope(schema) as db:
        channel = db.get(Channel, channel_id)
        if channel is None:
            raise EvaluationError("Canal não encontrado.")
        rows = sorted(load_channel_rows(db).get(channel_id, []), key=lambda r: r.published_at)
        views = [r.views for r in rows if r.views is not None][-NEIGHBORS:]
        if len(views) < MIN_NEIGHBORS:
            raise EvaluationError("Dados insuficientes: o canal tem menos de 5 vídeos.")
        last = db.scalar(
            select(Video).where(Video.channel_id == channel_id).order_by(Video.published_at.desc()).limit(1)
        )
    return float(median(views)), {
        "subscribers": channel.subscribers, "duration_s": last.duration_s,
        "category_id": last.category_id, "niche": channel.niche, "language": channel.language,
    }


def similar_videos(schema: str, embedding: list[float] | None, limit: int = 6) -> list[dict]:
    if embedding is None:
        return []
    query = (
        select(Video.id, Video.title, Video.thumbnail_url, DerivedMetric.multiplier)
        .join(ThumbFeatures, ThumbFeatures.video_id == Video.id)
        .join(DerivedMetric, DerivedMetric.video_id == Video.id)
        .order_by(ThumbFeatures.embedding.cosine_distance(embedding))
        .limit(limit)
    )
    with session_scope(schema) as db:
        return [dict(row._mapping) for row in db.execute(query)]


def evaluate(
    schema: str,
    thumbnails: list[bytes],
    titles: list[str],
    hashtags: list[str],
    channel_id: str | None = None,
    typical_views: float | None = None,
    subscribers: int | None = None,
    niche: str = "",
    duration_s: int = 600,
    publish_at: datetime | None = None,
    extract=None,
) -> dict:
    require_derived(schema)
    if not 1 <= len(thumbnails) <= 3 or not 1 <= len(titles) <= 3:
        raise EvaluationError("Envie de 1 a 3 thumbnails e de 1 a 3 títulos.")
    predictor = load_predictor(schema)
    if predictor is None:
        raise EvaluationError("Dados insuficientes: ainda não há modelo aprovado.")
    if channel_id:
        normal, info = channel_context(schema, channel_id)
    elif typical_views and typical_views > 0:
        normal = float(typical_views)
        info = {"subscribers": subscribers, "duration_s": duration_s, "category_id": None,
                "niche": niche, "language": "pt-BR"}
    else:
        raise EvaluationError("Escolha um canal ou informe suas views típicas.")
    context = context_features(published_at=publish_at or utcnow(), **info)

    thumbs = [(extract or extractor.extract_thumbnail)(data) for data in thumbnails]
    rows, keys = [], []
    for (t, (thumb, _, text)), (s, title) in itertools.product(enumerate(thumbs), enumerate(titles)):
        row = context | thumb | extractor.title_features(title, hashtags)
        row["text_title_overlap"] = extractor.text_title_overlap(text, title)
        rows.append(row)
        keys.append((t, s))
    quantiles = predictor.quantiles(rows)

    combos = []
    for (t, s), row, (q10, q50, q90) in zip(keys, rows, quantiles.tolist(), strict=True):
        contributions = predictor.contributions(row)
        reasons = []
        ranked = sorted(contributions.items(), key=lambda kv: -abs(kv[1]))
        for key, value in [kv for kv in ranked if kv[0] not in CONTEXT_KEYS][:4]:
            name, shown = phrases.describe(key, row[key])
            percent = math.expm1(value)
            verb = "puxa para cima" if percent >= 0 else "puxa para baixo"
            reasons.append(
                {"feature": key, "effect": percent,
                 "text": f"{name.capitalize()} ({shown}) {verb} a estimativa em {abs(percent):.0%}."}
            )
        suggestions = []
        for text, _, applies, change in phrases.SUGGESTIONS:
            if applies(row):
                delta = math.expm1(float(predictor.quantiles([row | change])[0][1]) - q50)
                if delta >= 0.01:
                    suggestions.append(
                        {"effect": delta, "text": f"{text}: diferença estimada de +{delta:.0%} nas views centrais."}
                    )
        low, mid, high = (round(normal * math.exp(q)) for q in (q10, q50, q90))
        combos.append(
            {
                "thumbnail": t,
                "title": s,
                "views": {"low": low, "mid": mid, "high": high},
                "multiplier": {"low": math.exp(q10), "mid": math.exp(q50), "high": math.exp(q90)},
                "steps": view_steps(normal, q10, q50, q90),
                "reasons": reasons,
                "suggestions": sorted(suggestions, key=lambda x: -x["effect"])[:3],
                "summary": f"Entre {br(low)} e {br(high)} views, mais provável perto de {br(mid)}.",
            }
        )
    combos.sort(key=lambda c: -c["multiplier"]["mid"])
    return {
        "notice": NOTICE,
        "demo": schema == "synthetic",
        "channel_normal": normal,
        "combinations": combos,
        "similar": similar_videos(schema, thumbs[combos[0]["thumbnail"]][1]),
    }
