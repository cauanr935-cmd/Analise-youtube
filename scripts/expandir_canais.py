"""Coleta canais novos dos dois nichos pela API oficial, lê as thumbnails e roda o teste final.

A escolha dos canais olha só tema, idioma e tamanho, nunca as views.
Uso (container destacado):
docker compose run -d --name yt-expansao -e HF_HUB_OFFLINE=1 -v "$PWD/backend/app:/srv/backend/app:ro" \
  -v "$PWD/scripts:/srv/scripts:ro" -e PYTHONPATH=/srv/backend backend python /srv/scripts/expandir_canais.py
"""

import hashlib
import json
import re

from sqlalchemy import func, select

from app.collector import commands, parse, quota
from app.collector.youtube import YouTubeClient
from app.config import get_settings
from app.db import session_scope
from app.features.pipeline import extract_pending
from app.gate import REAL
from app.model import pairwise
from app.models import Channel, ThumbFeatures, Video, utcnow

TARGET = 75  # canais novos por nicho
PER_CHANNEL = 40
NICHES = {
    "startups e build in public": (
        ["criando minha startup vlog", "build in public brasil", "jornada empreendedora vlog",
         "meu primeiro SaaS", "vida de founder", "abri minha empresa vlog", "empreendendo aos 20 anos",
         "diário de um programador empreendedor", "quanto faturei com meu SaaS", "bastidores da minha empresa",
         "programador criando produto", "larguei o emprego para empreender"],
        r"startup|empreend|empresa|neg[oó]cio|founder|saas|cliente|fatur|produto|program|dev\b|build",
    ),
    "vida universitária e vlogs": (
        ["vlog faculdade", "rotina universitária", "vlog estudante de engenharia", "vlog de medicina rotina",
         "morando sozinha faculdade vlog", "semana de provas vlog", "um dia na faculdade", "calouro vlog",
         "rotina estágio e faculdade", "study vlog brasil", "vlog universidade federal", "intercâmbio faculdade vlog"],
        r"faculdade|universi|estud|vlog|rotina|calour|prova|semana|morar|morando|est[aá]gio|um dia",
    ),
}
PORTUGUESE = re.compile(r"[ãõç]|\b(meu|minha|uma|como|você|não|dia|faculdade|rotina)\b", re.I)


def candidates(client, queries):
    found = []
    for query in queries:
        data = client._get("search", part="snippet", type="video", q=query, maxResults=50,
                           regionCode="BR", relevanceLanguage="pt", videoDuration="medium")
        found += [i["snippet"]["channelId"] for i in data.get("items", [])]
    return list(dict.fromkeys(found))


def fits(client, channel, pattern):
    stats = channel.get("statistics", {})
    if not 300 <= int(stats.get("subscriberCount", 0)) <= 3_000_000 or int(stats.get("videoCount", 0)) < 15:
        return None
    if channel["snippet"].get("country") not in (None, "BR"):
        return None
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    items = [i for i in client.videos(client.playlist_video_ids(playlist, PER_CHANNEL))
             if parse.is_collectable(i)]
    if len(items) < 10:
        return None
    titles = [i["snippet"]["title"] for i in items]
    languages = [i["snippet"].get("defaultAudioLanguage", "") for i in items]
    portuguese = sum(lang.startswith("pt") or (not lang and bool(PORTUGUESE.search(t)))
                     for lang, t in zip(languages, titles, strict=True))
    on_topic = sum(bool(re.search(pattern, t, re.I)) for t in titles)
    if portuguese < 0.7 * len(items) or on_topic < max(5, 0.25 * len(items)):
        return None
    return items


def main():
    client = YouTubeClient()
    test_file = get_settings().data_dir / pairwise.TEST_FILE
    with session_scope(REAL) as db:
        known = set(db.scalars(select(Channel.id)))
    chosen = []
    for niche, (queries, pattern) in NICHES.items():
        pool = [c for c in candidates(client, queries) if c not in known]
        print(f"{niche}: {len(pool)} candidatos", flush=True)
        added = 0
        for channel in client.channels(pool):
            if added >= TARGET:
                break
            try:
                items = fits(client, channel, pattern)
                if not items:
                    continue
                now = utcnow()
                with session_scope(REAL) as db:
                    commands.upsert_channel(db, channel, niche)
                    db.flush()
                    for item in items:
                        commands.upsert_video(db, item, commands.fetch_thumbnail, now)
            except quota.QuotaExceeded:
                print("cota do dia esgotada", flush=True)
                break
            except Exception as error:  # um canal com problema não para a coleta
                print("canal pulado:", type(error).__name__, flush=True)
                continue
            known.add(channel["id"])
            chosen.append(channel["id"])
            added += 1
            # metade dos canais novos fica fora do treino para sempre
            if int(hashlib.sha256(f"v2:{channel['id']}".encode()).hexdigest(), 16) % 2 == 0:
                with test_file.open("a") as f:
                    f.write(channel["id"] + "\n")
            if added % 10 == 0:
                print(f"{niche}: {added} canais", flush=True)
        print(f"{niche}: terminou com {added} canais novos", flush=True)

    total = 0
    while done := extract_pending(REAL, 200):
        total += done
        with session_scope(REAL) as db:
            have = db.scalar(select(func.count()).select_from(ThumbFeatures))
            videos = db.scalar(select(func.count()).select_from(Video))
        print(f"thumbnails lidas: {total} nesta rodada, {have} de {videos}", flush=True)

    report = pairwise.train(REAL)
    print("RESULTADO", json.dumps({k: v for k, v in report.items() if k != "tried"}, ensure_ascii=False))
    print("canais novos:", len(chosen), flush=True)


if __name__ == "__main__":
    main()
