"""Validação de ponta a ponta: pares reais de canais fora do treino passando pelo Avaliador.

Como na tela: imagem baixada de novo, título, uma só duração para as duas opções e sem hashtags.
"""

import json
import math
import random
import time

from app.collector.commands import fetch_thumbnail
from app.config import get_settings
from app.db import session_scope
from app.evaluate import service
from app.model import pairwise
from app.models import Channel, Video

PER_CHANNEL = 4
random.seed(2026)

rows = pairwise.load("public")
with session_scope("public") as db:  # load() não traz o ID; a mesma consulta identifica cada linha
    videos = {}
    for v in db.query(Video).all():
        videos.setdefault((v.channel_id, v.duration_s), []).append(
            (v.published_at, v.id, v.title, v.thumbnail_url))
    titles_by_id = {c.id: c.title for c in db.query(Channel).all()}

test_ids = set((get_settings().data_dir / pairwise.TEST_FILE).read_text().split())


def find(row):
    """Acha o vídeo da linha pelo canal, duração e embedding do título."""
    from app.models import TitleFeatures

    duration = round(math.exp(row["attrs"][pairwise.ATTRIBUTES.index("duration_log")]))
    with session_scope("public") as db:
        for _, video_id, title, url in videos[(row["channel"], duration)]:
            features = db.get(TitleFeatures, video_id)
            if features is not None and abs(float(features.embedding[0]) - float(row["title"][0])) < 1e-6:
                return title, url, duration
    raise LookupError("vídeo não encontrado")


results, skipped, started = {}, 0, time.time()
for channel, (a, b) in sorted(pairwise.pairs(rows).items()):
    if channel not in test_ids:
        continue
    candidates = list(zip(a.tolist(), b.tolist(), strict=True))
    random.shuffle(candidates)
    done = 0
    for i, j in candidates:
        if done == PER_CHANNEL:
            break
        if random.random() < 0.5:  # a ordem de envio não pode favorecer quem venceu
            i, j = j, i
        try:
            (title_i, url_i, dur_i), (title_j, url_j, dur_j) = find(rows[i]), find(rows[j])
            images = [fetch_thumbnail(url_i), fetch_thumbnail(url_j)]
            if not all(images):
                skipped += 1
                continue
            out = service.evaluate("public", images, [title_i, title_j], [], typical_views=1000,
                                   duration_s=round(math.sqrt(dur_i * dur_j)))
        except Exception as error:
            skipped += 1
            print("falha:", type(error).__name__, error, flush=True)
            continue
        order = [(o["thumbnail"], o["title"]) for o in out["ranking"]["order"]]
        right = (order.index((0, 0)) < order.index((1, 1))) == (rows[i]["y"] > rows[j]["y"])
        results.setdefault(channel, []).append(int(right))
        done += 1
    print(f"{len(results)} canais, {sum(map(len, results.values()))} pares, "
          f"{time.time() - started:.0f}s", flush=True)

per_channel = {c: (sum(v), len(v)) for c, v in results.items()}
import numpy as np

values = np.array([h / n for h, n in per_channel.values()])
rng = np.random.default_rng(7)
boots = values[rng.integers(0, len(values), (2000, len(values)))].mean(axis=1)
own = {titles_by_id[c]: ("fora do treino" if c in test_ids else "no treino")
       for c in titles_by_id if any(n in titles_by_id[c] for n in ("Daniel Lima", "Kipper", "Gobbi"))}
print("RESULTADO", json.dumps({
    "por_canal": float(values.mean()), "ic95": [float(np.quantile(boots, q)) for q in (0.025, 0.975)],
    "por_par": sum(h for h, _ in per_channel.values()) / sum(n for _, n in per_channel.values()),
    "canais": len(values), "pares": int(sum(n for _, n in per_channel.values())), "pulados": skipped,
    "seus_canais": own,
}, ensure_ascii=False), flush=True)
