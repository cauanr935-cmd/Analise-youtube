"""Comandos de coleta. Todos usam upsert: podem ser retomados e rodados duas vezes."""

from collections.abc import Callable
from datetime import datetime, timedelta
from hashlib import sha256

import httpx
from sqlalchemy import delete, select

from app.collector import parse
from app.collector.youtube import YouTubeClient, chunks
from app.db import session_scope
from app.gate import REAL, derived_enabled
from app.models import Channel, DerivedMetric, Evaluation, QuotaLog, Video, VideoStat, utcnow

DAY_MARKS = (1, 3, 7, 28)
REFRESH_AFTER = timedelta(days=25)
RAW_LIMIT = timedelta(days=30)
LONG_LIMIT = timedelta(days=36 * 30)

Fetcher = Callable[[str], bytes | None]


def fetch_thumbnail(url: str) -> bytes | None:
    """Imagem fica só em memória. Só aceita o CDN de thumbnails do YouTube."""
    if httpx.URL(url).host not in {"i.ytimg.com", "img.youtube.com"}:
        return None
    try:
        response = httpx.get(url, timeout=20)
    except httpx.HTTPError:
        return None
    return response.content if response.status_code == 200 else None


def upsert_channel(db, item: dict, niche: str | None = None) -> None:
    channel = db.get(Channel, item["id"]) or Channel(id=item["id"])
    for key, value in parse.channel_fields(item).items():
        setattr(channel, key, value)
    channel.niche = niche or channel.niche
    channel.fetched_at = utcnow()
    db.add(channel)


def add_channels(client: YouTubeClient, entries: list[tuple[str, str | None]]) -> int:
    """entries: (ID UC... ou @handle, nicho)."""
    ids = {ref: niche for ref, niche in entries if parse.CHANNEL_ID_RE.match(ref)}
    added = 0
    with session_scope(REAL) as db:
        for item in client.channels(list(ids)):
            upsert_channel(db, item, ids[item["id"]])
            added += 1
    for ref, niche in entries:
        if ref in ids:
            continue
        item = client.channel_by_handle(ref)
        if item:
            with session_scope(REAL) as db:
                upsert_channel(db, item, niche)
            added += 1
    return added


def discover_channels(client: YouTubeClient, query: str, niche: str, max_total: int = 500) -> int:
    found = client.search_channels(query)
    with session_scope(REAL) as db:
        known = set(db.scalars(select(Channel.id)))
        new = [c for c in dict.fromkeys(found) if c not in known][: max(0, max_total - len(known))]
        for item in client.channels(new):
            upsert_channel(db, item, niche)
    return len(new)


def record_stats(db, video_id: str, stats: dict, published_at: datetime, now: datetime) -> None:
    age = (now - published_at).days
    today = now.date()
    row = db.scalar(select(VideoStat).where(VideoStat.video_id == video_id, VideoStat.collected_on == today))
    row = row or VideoStat(video_id=video_id, collected_on=today)
    row.collected_at = now
    row.day_mark = age if age in DAY_MARKS else row.day_mark
    row.views = parse.optional_int(stats, "viewCount")
    row.likes = parse.optional_int(stats, "likeCount")
    row.comments = parse.optional_int(stats, "commentCount")
    db.add(row)


def needs_thumbnail(video: Video, url: str, published_at: datetime, now: datetime) -> bool:
    """Vídeo novo (até 28 dias) é conferido a cada visita; os demais, uma vez por semana.

    Baixar todas as thumbnails todo dia custaria cerca de 1 GB por dia.
    """
    if not video.thumb_hash or video.thumbnail_url != url:
        return True
    if (now - published_at).days <= 28:
        return True
    return int(sha256(video.id.encode()).hexdigest(), 16) % 7 == now.toordinal() % 7


def upsert_video(db, item: dict, fetch: Fetcher, now: datetime) -> None:
    fields = parse.video_fields(item)
    video = db.get(Video, item["id"]) or Video(id=item["id"], changed=False)
    title_hash = parse.sha256(fields["title"].encode())
    url = fields["thumbnail_url"]
    image = fetch(url) if url and needs_thumbnail(video, url, fields["published_at"], now) else None
    thumb_hash = parse.sha256(image) if image else None
    if video.title_hash and video.title_hash != title_hash:
        video.changed = True
    if video.thumb_hash and thumb_hash and video.thumb_hash != thumb_hash:
        video.changed = True
    for key, value in fields.items():
        setattr(video, key, value)
    video.title_hash = title_hash
    video.thumb_hash = thumb_hash or video.thumb_hash
    video.fetched_at = now
    db.add(video)
    db.flush()
    record_stats(db, video.id, item.get("statistics", {}), video.published_at, now)


def sync_videos(client: YouTubeClient, per_channel: int = 60, fetch: Fetcher = fetch_thumbnail) -> int:
    """Canais há mais tempo sem sincronizar vão primeiro, para retomar de onde a cota parou."""
    with session_scope(REAL) as db:
        newest = dict(db.execute(select(Video.channel_id, Video.fetched_at).order_by(Video.fetched_at)).all())
        channels = list(db.scalars(select(Channel).where(Channel.uploads_playlist_id.is_not(None))))
    channels.sort(key=lambda c: (c.id in newest, newest.get(c.id) or c.fetched_at))
    total = 0
    for channel in channels:
        ids = client.playlist_video_ids(channel.uploads_playlist_id, per_channel)
        items = [i for i in client.videos(ids) if parse.is_collectable(i)]
        now = utcnow()
        with session_scope(REAL) as db:  # commit por canal
            for item in items:
                upsert_video(db, item, fetch, now)
        total += len(items)
    return total


def snapshot_stats(client: YouTubeClient) -> int:
    """Vídeos novos (até 28 dias) que ainda não têm registro hoje."""
    now = utcnow()
    with session_scope(REAL) as db:
        done = select(VideoStat.video_id).where(VideoStat.collected_on == now.date())
        pending = dict(
            db.execute(
                select(Video.id, Video.published_at).where(
                    Video.published_at >= now - timedelta(days=29), Video.id.not_in(done)
                )
            ).all()
        )
    count = 0
    for part in chunks(list(pending)):
        items = client.videos(part)
        with session_scope(REAL) as db:
            for item in items:
                record_stats(db, item["id"], item.get("statistics", {}), pending[item["id"]], now)
                count += 1
    return count


def purge_expired(now: datetime | None = None) -> None:
    """Apaga o que venceu. Não precisa de chave: roda mesmo se a renovação falhar."""
    now = now or utcnow()
    stats_limit = LONG_LIMIT if derived_enabled() else RAW_LIMIT
    with session_scope(REAL) as db:
        db.execute(delete(Video).where(Video.fetched_at < now - RAW_LIMIT))
        db.execute(delete(Channel).where(Channel.fetched_at < now - RAW_LIMIT))
        db.execute(delete(VideoStat).where(VideoStat.collected_at < now - stats_limit))
        db.execute(delete(DerivedMetric).where(DerivedMetric.computed_at < now - LONG_LIMIT))
        db.execute(delete(QuotaLog).where(QuotaLog.day < (now - timedelta(days=365)).date()))
        for evaluation in db.scalars(select(Evaluation)):
            kept = {
                mark: value
                for mark, value in evaluation.actual.items()
                if datetime.fromisoformat(value["collected_at"]) >= now - stats_limit
            }
            if kept != evaluation.actual:
                evaluation.actual = kept


def refresh_or_delete(client: YouTubeClient, fetch: Fetcher = fetch_thumbnail) -> tuple[int, int]:
    now = utcnow()
    with session_scope(REAL) as db:
        stale_videos = list(db.scalars(select(Video.id).where(Video.fetched_at < now - REFRESH_AFTER)))
        stale_channels = list(db.scalars(select(Channel.id).where(Channel.fetched_at < now - REFRESH_AFTER)))
    renewed = removed = 0
    for part in chunks(stale_channels):
        items = client.channels(part)
        gone = set(part) - {i["id"] for i in items}
        with session_scope(REAL) as db:
            for item in items:
                upsert_channel(db, item)
            db.execute(delete(Channel).where(Channel.id.in_(gone)))
        renewed, removed = renewed + len(items), removed + len(gone)
    for part in chunks(stale_videos):
        items = [i for i in client.videos(part) if parse.is_collectable(i)]
        gone = set(part) - {i["id"] for i in items}
        with session_scope(REAL) as db:
            for item in items:
                upsert_video(db, item, fetch, now)
            db.execute(delete(Video).where(Video.id.in_(gone)))
        renewed, removed = renewed + len(items), removed + len(gone)
    return renewed, removed


def track_evaluations(client: YouTubeClient) -> int:
    """Fase 8: views do vídeo publicado no 1º, 3º, 7º e 28º dia."""
    now = utcnow()
    with session_scope(REAL) as db:
        rows = list(db.scalars(select(Evaluation).where(Evaluation.published_video_id.is_not(None))))
        items = {i["id"]: i for i in client.videos([r.published_video_id for r in rows])} if rows else {}
        count = 0
        for row in rows:
            item = items.get(row.published_video_id)
            if not item:
                continue
            published = parse.parse_time(item["snippet"]["publishedAt"])
            row.published_at = published
            age = (now - published).days
            if age in DAY_MARKS:
                stats = item.get("statistics", {})
                row.actual = row.actual | {
                    str(age): {
                        "views": parse.optional_int(stats, "viewCount"),
                        "likes": parse.optional_int(stats, "likeCount"),
                        "comments": parse.optional_int(stats, "commentCount"),
                        "collected_at": now.isoformat(),
                    }
                }
                count += 1
    return count
