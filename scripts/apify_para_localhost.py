"""Leva ao banco os vídeos achados pelo Apify, relidos pela API oficial do YouTube.

Do Apify só saem os IDs e o nicho; título, thumbnail e números vêm da API.
Uso: docker compose exec -T backend python - "$(cat data/apify/videos.csv)" < scripts/apify_para_localhost.py
"""

import csv
import io
import sys

from app.collector import commands, parse
from app.collector.youtube import YouTubeClient
from app.db import session_scope
from app.gate import REAL
from app.models import Channel, utcnow

linhas = list(csv.DictReader(io.StringIO(sys.argv[1])))
client = YouTubeClient()
with session_scope(REAL) as db:
    conhecidos = {c for (c,) in db.query(Channel.id)}
canais = {l["canal_id"]: l["nicho"] for l in linhas if l["canal_id"] not in conhecidos}
print("canais novos:", commands.add_channels(client, list(canais.items())))

itens = [i for i in client.videos([l["video_id"] for l in linhas]) if parse.is_collectable(i)]
agora = utcnow()
with session_scope(REAL) as db:
    presentes = {c for (c,) in db.query(Channel.id)}
    itens = [i for i in itens if i["snippet"]["channelId"] in presentes]
    for item in itens:
        commands.upsert_video(db, item, commands.fetch_thumbnail, agora)
print(f"vídeos gravados: {len(itens)} de {len(linhas)}")
