"""Extrai atributos dos vídeos do banco que ainda não têm (ou têm versão antiga)."""

from sqlalchemy import or_, select

from app.collector.commands import Fetcher, fetch_thumbnail
from app.db import session_scope
from app.features import extractor, siglip
from app.gate import require_derived
from app.models import ThumbFeatures, TitleFeatures, Video


def extract_pending(schema: str, limit: int = 1000, fetch: Fetcher = fetch_thumbnail) -> int:
    require_derived(schema)
    version = extractor.EXTRACTOR_VERSION
    with session_scope(schema) as db:
        videos = list(
            db.scalars(
                select(Video)
                .outerjoin(ThumbFeatures)
                .where(or_(ThumbFeatures.video_id.is_(None), ThumbFeatures.extractor_version != version))
                .limit(limit)
            )
        )
    done = 0
    for video in videos:
        image = fetch(video.thumbnail_url)
        if not image:
            continue
        features, embedding, text = extractor.extract_thumbnail(image)
        title = extractor.title_features(video.title, video.hashtags)
        title["text_title_overlap"] = extractor.text_title_overlap(text, video.title)
        with session_scope(schema) as db:
            db.merge(
                ThumbFeatures(
                    video_id=video.id, extractor_version=version, features=features, embedding=embedding
                )
            )
            db.merge(
                TitleFeatures(
                    video_id=video.id,
                    extractor_version=version,
                    features=title,
                    embedding=siglip.embed_text(video.title),
                )
            )
        done += 1
    return done
