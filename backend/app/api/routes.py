import json
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on

from app.api.auth import require_login
from app.api.images import read_image
from app.collector import commands, parse, quota
from app.collector.youtube import YouTubeClient, YouTubeError
from app.config import get_settings
from app.db import session_scope
from app.evaluate import service
from app.features import golden
from app.features.extractor import VisionUnavailable
from app.features.schema import style_labels
from app.gate import REAL, analysis_schema, derived_enabled
from app.metrics import horizon
from app.model.train import model_dir
from app.models import (
    Channel,
    DerivedMetric,
    Evaluation,
    JobRun,
    Pattern,
    ThumbFeatures,
    Video,
    VideoStat,
    utcnow,
)

router = APIRouter(dependencies=[Depends(require_login)])


def as_dict(row) -> dict:
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


@router.get("/status")
def status():
    schema = analysis_schema()
    reports = sorted(model_dir(schema).glob("2*/report.json")) if model_dir(schema).exists() else []
    return {
        "derived_enabled": derived_enabled(),
        "demo": schema != REAL,
        "model_ready": (model_dir(schema) / "current" / "meta.json").exists(),
        "ranking_ready": (model_dir(schema) / "pairwise" / "model.joblib").exists(),
        "last_report": json.loads(reports[-1].read_text()) if reports else None,
        "styles": {k: v["name"] for k, v in style_labels().items()},
        "notice": service.NOTICE,
    }


@router.get("/channels")
def channels():
    with session_scope(analysis_schema()) as db:
        rows = db.scalars(select(Channel).order_by(Channel.title).limit(1000))
        return [{"id": c.id, "title": c.title, "niche": c.niche} for c in rows]


@router.post("/evaluations")
def create_evaluation(
    thumbnails: list[UploadFile] = File(...),
    titles: list[str] = Form(...),
    hashtags: str = Form(""),
    channel_id: str = Form(""),
    typical_views: float | None = Form(None),
    subscribers: int | None = Form(None, ge=0),
    niche: str = Form(""),
    duration_s: int = Form(600, gt=180),
):
    images = [read_image(f)[0] for f in thumbnails[: service.MAX_THUMBNAILS + 1]]
    titles = [t.strip()[:200] for t in titles if t.strip()]
    tags = parse.hashtags(" ".join(f"#{t.lstrip('#')}" for t in hashtags.split()))
    try:
        result = service.evaluate(
            analysis_schema(), images, titles, tags, channel_id or None, typical_views,
            subscribers, niche, duration_s,
        )
    except service.EvaluationError as error:
        raise HTTPException(422, str(error)) from error
    except VisionUnavailable as error:
        raise HTTPException(503, str(error)) from error
    if not result["combinations"]:  # nada previsto, nada a comparar depois
        return {"id": None, **result}
    with session_scope(REAL) as db:
        row = Evaluation(
            request={"titles": titles, "hashtags": tags, "channel_id": channel_id}, result=result, actual={}
        )
        db.add(row)
        db.flush()
        return {"id": row.id, **result}


@router.get("/evaluations")
def list_evaluations():
    with session_scope(REAL) as db:
        rows = db.scalars(select(Evaluation).order_by(Evaluation.created_at.desc()).limit(50))
        return [as_dict(r) for r in rows]


class PublishedVideo(BaseModel):
    url: str


@router.put("/evaluations/{evaluation_id}/video")
def link_video(evaluation_id: int, body: PublishedVideo):
    video_id = parse.video_id_from(body.url)
    if not video_id:
        raise HTTPException(422, "Link de vídeo inválido.")
    with session_scope(REAL) as db:
        row = db.get(Evaluation, evaluation_id)
        if not row:
            raise HTTPException(404, "Avaliação não encontrada.")
        row.published_video_id, row.actual = video_id, {}
    return {"video_id": video_id}


@router.get("/patterns")
def patterns(niche: str = "", size_band: str = ""):
    schema = analysis_schema()
    with session_scope(schema) as db:
        rows = db.scalars(
            select(Pattern)
            .where(Pattern.niche == niche, Pattern.size_band == size_band)
            .order_by(Pattern.median_multiplier.desc())
        )
        found = [as_dict(r) for r in rows]
        ids = [i for p in found for i in p["examples"]]
        videos = {
            v.id: {"id": v.id, "title": v.title, "thumbnail_url": v.thumbnail_url}
            for v in db.scalars(select(Video).where(Video.id.in_(ids)))
        }
        for p in found:
            p["examples"] = [videos[i] for i in p["examples"] if i in videos]
        niches = sorted(filter(None, db.scalars(select(Channel.niche).distinct())))
    return {"demo": schema != REAL, "niches": niches, "patterns": found}


@router.get("/horizons")
def views_over_time(channel_id: str = "", typical_views: float | None = Query(None, gt=0)):
    return {"horizons": horizon.horizons(analysis_schema(), channel_id or None, typical_views),
            "notice": service.NOTICE}


@router.get("/factors")
def factors():
    schema = analysis_schema()
    return {"demo": schema != REAL, "factors": horizon.factors(schema)}


class PatternName(BaseModel):
    signature: str
    name: str


@router.patch("/patterns")
def rename_pattern(body: PatternName):
    with session_scope(analysis_schema()) as db:
        for row in db.scalars(select(Pattern).where(Pattern.signature == body.signature)):
            row.custom_name = body.name.strip()[:120] or None
    return {"ok": True}


@router.get("/videos")
def videos(
    source: str = Query("analysis", pattern="^(analysis|real)$"),
    q: str = "",
    sort: str = Query("published_at", pattern="^(published_at|views|likes|comments|multiplier)$"),
    page: int = Query(1, ge=1),
):
    """source=real sem o aceite mostra só dados públicos crus, sem atributo nem multiplicador."""
    schema = REAL if source == "real" else analysis_schema()
    derived = schema != REAL or derived_enabled()
    latest = (
        select(VideoStat).ext(distinct_on(VideoStat.video_id))
        .order_by(VideoStat.video_id, VideoStat.collected_at.desc()).subquery()
    )
    columns = [Video.id, Video.title, Video.thumbnail_url, Video.hashtags, Video.published_at,
               Channel.title.label("channel"), latest.c.views, latest.c.likes, latest.c.comments]
    order = {"published_at": Video.published_at, "views": latest.c.views,
             "likes": latest.c.likes, "comments": latest.c.comments}
    if derived:
        columns += [DerivedMetric.multiplier, ThumbFeatures.features]
        order["multiplier"] = DerivedMetric.multiplier
    query = select(*columns).join(Channel, Video.channel_id == Channel.id)
    query = query.outerjoin(latest, latest.c.video_id == Video.id)
    if derived:
        query = query.outerjoin(DerivedMetric, DerivedMetric.video_id == Video.id)
        query = query.outerjoin(ThumbFeatures, ThumbFeatures.video_id == Video.id)
    if q:
        query = query.where(Video.title.icontains(q, autoescape=True))
    query = query.order_by(order.get(sort, Video.published_at).desc().nulls_last(), Video.id)
    with session_scope(schema) as db:
        total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
        rows = [dict(r._mapping) for r in db.execute(query.limit(50).offset((page - 1) * 50))]
    return {"demo": schema != REAL, "derived": derived, "total": total, "videos": rows}


@router.get("/collection")
def collection():
    now = utcnow()
    with session_scope(REAL) as db:
        counts = {
            "channels": db.scalar(select(func.count()).select_from(Channel)),
            "videos": db.scalar(select(func.count()).select_from(Video)),
            "expiring": db.scalar(
                select(func.count()).select_from(Video).where(Video.fetched_at < now - timedelta(days=25))
            ),
        }
        jobs = [as_dict(j) for j in db.scalars(select(JobRun).order_by(JobRun.started_at.desc()).limit(20))]
    return counts | {
        "jobs": jobs,
        "has_key": bool(get_settings().youtube_api_key.get_secret_value()),
        "quota": [
            {"bucket": b, "used": quota.used_today(b), "limit": quota.limit_for(b)}
            for b in ("general", "search")
        ],
    }


class NewChannel(BaseModel):
    ref: str
    niche: str | None = None


@router.post("/channels")
def add_channel(body: NewChannel):
    try:
        added = commands.add_channels(YouTubeClient(), [(body.ref.strip(), body.niche or None)])
    except (YouTubeError, quota.QuotaExceeded) as error:
        raise HTTPException(400, str(error)) from error
    if not added:
        raise HTTPException(404, "Canal não encontrado. Use o ID (UC...) ou o @handle.")
    return {"added": added}


@router.get("/golden")
def golden_list():
    labels = golden.read_labels()
    return [{"name": n, "label": labels.get(n)} for n in golden.images()]


@router.post("/golden")
def golden_upload(files: list[UploadFile] = File(...)):
    for upload in files[:50]:
        data, suffix = read_image(upload)
        (golden.golden_dir() / f"{uuid.uuid4().hex}{suffix}").write_bytes(data)
    return {"ok": True}


@router.get("/golden/{name}")
def golden_image(name: str):
    if name not in golden.images():
        raise HTTPException(404, "Imagem não encontrada.")
    return FileResponse(golden.golden_dir() / name)


@router.put("/golden/{name}")
def golden_label(name: str, label: dict):
    if name not in golden.images():
        raise HTTPException(404, "Imagem não encontrada.")
    allowed = {"face_count", "has_text"} | {f"style_{k}" for k in style_labels()}
    golden.save_label(name, {k: int(v) for k, v in label.items() if k in allowed})
    return {"ok": True}
