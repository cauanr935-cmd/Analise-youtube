import itertools
import math
from datetime import datetime

from sqlalchemy import select

from app.dataset import context_features
from app.db import session_scope
from app.evaluate import phrases
from app.evaluate.diagnose import diagnose
from app.features import extractor
from app.features.schema import CONTEXT_KEYS
from app.gate import require_derived
from app.metrics.horizon import horizons
from app.metrics.multiplier import MIN_NEIGHBORS, NEIGHBORS, load_channel_rows
from app.model.pairwise import load_comparator
from app.model.predictor import load_predictor
from app.model.scoring import view_steps
from app.models import Channel, DerivedMetric, ThumbFeatures, Video, utcnow

NOTICE = "Estimativa própria, não é dado do YouTube"
MAX_THUMBNAILS = 10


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


def diagnose_thumbnails(thumbs: list[tuple], titles: list[str]) -> list[dict]:
    """Retira o layout dos atributos e devolve os pontos a rever de cada thumbnail."""
    out = []
    for index, (thumb, _, text) in enumerate(thumbs):
        layout = thumb.pop("layout", None)
        if layout is None:
            continue
        repeated = [n + 1 for n, title in enumerate(titles) if extractor.text_title_overlap(text, title) >= 0.6]
        out.append({"thumbnail": index, "items": diagnose(thumb, layout, repeated)})
    return out


def rank_options(comparator, thumbs, titles, hashtags, duration_s, embed=None,
                 channel_id=None, over_time=None) -> dict | None:
    """Ordena as combinações e estima quanto cada uma rende em relação ao vídeo típico do canal."""
    if comparator is None:
        return None
    if embed is None:
        from app.features.siglip import embed_text as embed
    title_vectors = [embed(title) for title in titles]
    rows, keys = [], []
    for (t, (thumb, vector, text)), (s, title) in itertools.product(enumerate(thumbs), enumerate(titles)):
        rows.append(
            thumb | extractor.title_features(title, hashtags)
            | {"text_title_overlap": extractor.text_title_overlap(text, title),
               "duration_log": math.log(duration_s), "thumb": vector, "title": title_vectors[s]}
        )
        keys.append({"thumbnail": t, "title": s})
    scored = sorted(zip(comparator.scores(rows), range(len(keys)), strict=True), key=lambda x: -x[0])
    order = []
    for score, index in scored:
        factor = comparator.factor(score, channel_id)
        views = [
            {"days": p["days"]} | {k: round(p[k] * factor) for k in ("low", "mid", "high")}
            for p in (over_time or {}).get("points", [])
        ]
        order.append(keys[index] | {"factor": factor, "views": views})
    return {"accuracy": comparator.accuracy, "order": order}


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
    embed=None,
) -> dict:
    require_derived(schema)
    if not 1 <= len(thumbnails) <= MAX_THUMBNAILS or not 1 <= len(titles) <= 3:
        raise EvaluationError(f"Envie de 1 a {MAX_THUMBNAILS} thumbnails e de 1 a 3 títulos.")
    over_time = horizons(schema, channel_id, typical_views)  # não depende do modelo aprovado
    predictor = load_predictor(schema)
    comparator = load_comparator(schema)
    if predictor is None:  # sem ele não há faixa de views: diagnóstico da imagem e, se houver, ranking
        style = comparator is not None  # só o comparador usa o SigLIP
        read = extract or (lambda data: extractor.extract_thumbnail(data, style=style))
        thumbs = [read(data) for data in thumbnails]
        return {
            "ranking": rank_options(comparator, thumbs, titles, hashtags, duration_s, embed, channel_id, over_time),
            "notice": NOTICE, "demo": schema == "synthetic", "channel_normal": None, "combinations": [],
            "horizons": over_time, "diagnostics": diagnose_thumbnails(thumbs, titles), "similar": [],
        }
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
    diagnostics = diagnose_thumbnails(thumbs, titles)
    ranking = rank_options(comparator, thumbs, titles, hashtags, duration_s, embed, channel_id, over_time)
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
        for text, applies, change in phrases.SUGGESTIONS:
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
        "horizons": over_time,
        "ranking": ranking,
        "combinations": combos,
        "diagnostics": diagnostics,
        "similar": similar_videos(schema, thumbs[combos[0]["thumbnail"]][1]),
    }
