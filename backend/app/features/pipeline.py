"""Extrai atributos dos vídeos do banco que ainda não têm (ou têm versão antiga)."""

import logging

from sqlalchemy import or_, select

from app.collector.commands import Fetcher, fetch_thumbnail
from app.db import session_scope
from app.features import extractor, siglip
from app.gate import require_derived
from app.models import ThumbFeatures, TitleFeatures, Video

log = logging.getLogger(__name__)


def extract_pending(
    schema: str, limit: int = 1000, fetch: Fetcher = fetch_thumbnail, shard: int = 0, shards: int = 1
) -> int:
    """shard/shards dividem os vídeos entre processos paralelos."""
    require_derived(schema)
    version = extractor.EXTRACTOR_VERSION
    with session_scope(schema) as db:
        videos = list(
            db.scalars(
                select(Video)
                .outerjoin(ThumbFeatures)
                .where(or_(ThumbFeatures.video_id.is_(None), ThumbFeatures.extractor_version != version))
                .order_by(Video.id)
            )
        )
    videos = videos[shard::shards][:limit] if shards > 1 else videos[:limit]
    done = 0
    for video in videos:
        try:
            image = fetch(video.thumbnail_url)
            if not image:
                continue
            features, embedding, text = extractor.extract_thumbnail(image)
            features.pop("layout", None)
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
        except Exception:  # um vídeo com problema não derruba o lote; fica para a próxima rodada
            log.exception("Falha ao extrair o vídeo %s", video.id)
    return done
