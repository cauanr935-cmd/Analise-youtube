"""Cliente da YouTube Data API v3. A chave vai no cabeçalho, nunca na URL (URLs vazam em log)."""

import time
from collections.abc import Iterator

import httpx

from app.collector import quota
from app.config import get_settings

BASE_URL = "https://www.googleapis.com/youtube/v3"
BATCH = 50


class YouTubeError(RuntimeError):
    pass


def chunks(items: list, size: int = BATCH) -> Iterator[list]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


class YouTubeClient:
    def __init__(self, api_key: str | None = None, transport: httpx.BaseTransport | None = None):
        key = api_key or get_settings().youtube_api_key.get_secret_value()
        if not key:
            raise YouTubeError("YOUTUBE_API_KEY vazia. Preencha o .env na raiz do projeto.")
        self._http = httpx.Client(
            base_url=BASE_URL, headers={"X-goog-api-key": key}, timeout=30, transport=transport
        )

    def _get(self, resource: str, **params) -> dict:
        for attempt in range(3):
            quota.spend(f"{resource}.list")
            response = self._http.get(f"/{resource}", params=params)
            if response.status_code < 500:
                break
            time.sleep(2**attempt)
        if response.status_code != 200:
            try:
                message = response.json()["error"]["message"]
            except (ValueError, KeyError):
                message = "erro sem detalhe"
            raise YouTubeError(f"{resource}.list: HTTP {response.status_code}: {message}")
        return response.json()

    def channels(self, ids: list[str]) -> list[dict]:
        out = []
        for part in chunks(ids):
            data = self._get("channels", part="snippet,statistics,contentDetails", id=",".join(part))
            out += data.get("items", [])
        return out

    def channel_by_handle(self, handle: str) -> dict | None:
        data = self._get("channels", part="snippet,statistics,contentDetails", forHandle=handle)
        items = data.get("items", [])
        return items[0] if items else None

    def playlist_video_ids(self, playlist_id: str, limit: int = 60) -> list[str]:
        ids, token = [], None
        while len(ids) < limit:
            params = {"part": "contentDetails", "playlistId": playlist_id, "maxResults": BATCH}
            if token:
                params["pageToken"] = token
            data = self._get("playlistItems", **params)
            ids += [i["contentDetails"]["videoId"] for i in data.get("items", [])]
            token = data.get("nextPageToken")
            if not token:
                break
        return ids[:limit]

    def videos(self, ids: list[str]) -> list[dict]:
        out = []
        for part in chunks(ids):
            data = self._get(
                "videos",
                part="snippet,contentDetails,statistics,liveStreamingDetails",
                id=",".join(part),
            )
            out += data.get("items", [])
        return out

    def search_channels(self, query: str) -> list[str]:
        data = self._get(
            "search",
            part="snippet",
            type="channel",
            q=query,
            maxResults=BATCH,
            regionCode="BR",
            relevanceLanguage="pt",
        )
        return [i["id"]["channelId"] for i in data.get("items", [])]
