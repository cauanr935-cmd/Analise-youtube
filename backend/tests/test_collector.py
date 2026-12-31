from datetime import timedelta

import httpx
import pytest
from sqlalchemy import func, select

from app.collector import commands, quota
from app.collector.youtube import YouTubeClient
from app.db import session_scope
from app.models import Channel, Video, VideoStat, utcnow

CHANNEL_ID = "UC" + "a" * 22


class FakeYouTube:
    """Respostas gravadas no formato da API; nenhuma chamada real."""

    def __init__(self):
        published = (utcnow() - timedelta(days=3, hours=1)).isoformat()
        self.videos = {
            "video000001": self.video("video000001", "PT10M", published),
            "short000001": self.video("short000001", "PT59S", published),
        }
        self.requests = []

    def video(self, video_id, duration, published):
        return {
            "id": video_id,
            "snippet": {"channelId": CHANNEL_ID, "title": "Meu vídeo #dica", "publishedAt": published,
                        "thumbnails": {"high": {"url": "https://i.ytimg.com/x.jpg"}}},
            "contentDetails": {"duration": duration},
            "statistics": {"viewCount": "10"},
        }

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        resource = request.url.path.rsplit("/", 1)[-1]
        if resource == "channels":
            items = [{"id": CHANNEL_ID, "snippet": {"title": "Canal"},
                      "statistics": {"subscriberCount": "100"},
                      "contentDetails": {"relatedPlaylists": {"uploads": "UUx"}}}]
        elif resource == "playlistItems":
            items = [{"contentDetails": {"videoId": i}} for i in self.videos]
        else:
            ids = request.url.params["id"].split(",")
            items = [self.videos[i] for i in ids if i in self.videos]
        return httpx.Response(200, json={"items": items})


def count(model):
    with session_scope("public") as db:
        return db.scalar(select(func.count()).select_from(model))


def test_sync_is_idempotent_and_expired_videos_leave(clean_real):
    fake = FakeYouTube()
    client = YouTubeClient("chave-falsa", httpx.MockTransport(fake.handler))
    commands.add_channels(client, [(CHANNEL_ID, "tecnologia")])
    for _ in range(2):
        commands.sync_videos(client, fetch=lambda url: b"imagem")
    assert (count(Channel), count(Video), count(VideoStat)) == (1, 1, 1)
    with session_scope("public") as db:
        stat = db.scalar(select(VideoStat))
        assert (stat.views, stat.likes, stat.day_mark) == (10, None, 3)
        assert db.scalar(select(Video)).hashtags == ["dica"]
    assert all("chave-falsa" not in str(r.url) for r in fake.requests)
    assert quota.used_today("general") == len(fake.requests)

    commands.sync_videos(client, fetch=lambda url: b"outra imagem")
    with session_scope("public") as db:
        video = db.scalar(select(Video))
        assert video.changed
        video.fetched_at = utcnow() - timedelta(days=26)
    fake.videos.clear()  # saiu do ar
    assert commands.refresh_or_delete(client) == (0, 1)
    assert (count(Video), count(VideoStat)) == (0, 0)


def test_quota_stops_at_90_percent(clean_real):
    for _ in range(90):
        quota.spend("search.list")
    with pytest.raises(quota.QuotaExceeded):
        quota.spend("search.list")
    quota.spend("videos.list")  # contadores separados


def test_purge_without_api_key(clean_real):
    with session_scope("public") as db:
        db.add(Channel(id="old", title="x", fetched_at=utcnow() - timedelta(days=31)))
    commands.purge_expired()
    assert count(Channel) == 0


def test_old_thumbnails_are_checked_once_a_week():
    now = utcnow()
    video = Video(id="abc", thumb_hash="h", thumbnail_url="u")
    old, new = now - timedelta(days=90), now - timedelta(days=3)
    week = [now + timedelta(days=d) for d in range(7)]
    assert sum(commands.needs_thumbnail(video, "u", old, day) for day in week) == 1
    assert all(commands.needs_thumbnail(video, "u", new, day) for day in week[:3])
    assert commands.needs_thumbnail(video, "outra", old, now)
    assert commands.needs_thumbnail(Video(id="abc"), "u", old, now)
