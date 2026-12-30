import hashlib
import re
from datetime import datetime

DURATION_RE = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
HASHTAG_RE = re.compile(r"(?<!\w)#(\w+)")
CHANNEL_ID_RE = re.compile(r"^UC[\w-]{22}$")
VIDEO_ID_RE = re.compile(r"(?:v=|youtu\.be/|/shorts/|/embed/|^)([\w-]{11})(?:[?&#/]|$)")
SHORT_LIMIT_S = 180


def parse_duration(value: str) -> int:
    match = DURATION_RE.match(value or "")
    if not match:
        return 0
    d, h, m, s = (int(x or 0) for x in match.groups())
    return d * 86400 + h * 3600 + m * 60 + s


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def hashtags(*texts: str) -> list[str]:
    seen: dict[str, None] = {}
    for text in texts:
        for tag in HASHTAG_RE.findall(text or ""):
            seen.setdefault(tag.lower(), None)
    return list(seen)


def video_id_from(url_or_id: str) -> str | None:
    match = VIDEO_ID_RE.search(url_or_id.strip())
    return match.group(1) if match else None


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def optional_int(stats: dict, key: str) -> int | None:
    """Contagem escondida vira vazio, nunca zero."""
    return int(stats[key]) if key in stats else None


def is_collectable(item: dict) -> bool:
    """Fora: até 3 minutos (Shorts), lives e estreias."""
    if "liveStreamingDetails" in item:
        return False
    if item["snippet"].get("liveBroadcastContent", "none") != "none":
        return False
    return parse_duration(item["contentDetails"].get("duration", "")) > SHORT_LIMIT_S


def best_thumbnail(snippet: dict) -> str:
    thumbs = snippet.get("thumbnails", {})
    for size in ("maxres", "standard", "high", "medium", "default"):
        if size in thumbs:
            return thumbs[size]["url"]
    return ""


def channel_fields(item: dict) -> dict:
    stats = item.get("statistics", {})
    hidden = stats.get("hiddenSubscriberCount")
    return {
        "id": item["id"],
        "title": item["snippet"]["title"],
        "subscribers": None if hidden else optional_int(stats, "subscriberCount"),
        "uploads_playlist_id": item["contentDetails"]["relatedPlaylists"].get("uploads"),
    }


def video_fields(item: dict) -> dict:
    snippet = item["snippet"]
    description = snippet.get("description", "")
    return {
        "id": item["id"],
        "channel_id": snippet["channelId"],
        "title": snippet["title"],
        "description": description,
        "hashtags": hashtags(snippet["title"], description),
        "tags": snippet.get("tags", []),
        "duration_s": parse_duration(item["contentDetails"]["duration"]),
        "category_id": snippet.get("categoryId"),
        "published_at": parse_time(snippet["publishedAt"]),
        "thumbnail_url": best_thumbnail(snippet),
    }
