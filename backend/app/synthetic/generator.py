"""Base sintética com efeitos conhecidos, para validar métricas, padrões e modelo.

Efeitos embutidos (somados ao log do multiplicador): ver EFFECTS. Tudo o que não está ali
(pergunta no título, hashtags, cores além do contraste, estilos) não tem efeito nenhum.
"""

import math
import random
from datetime import timedelta

import numpy as np
from sqlalchemy import delete, insert

from app.db import session_scope
from app.features.schema import style_labels
from app.features.title import title_features
from app.gate import SYNTHETIC
from app.models import (
    EMBEDDING_DIM,
    Channel,
    DerivedMetric,
    Evaluation,
    Pattern,
    ThumbFeatures,
    TitleFeatures,
    Video,
    VideoStat,
    utcnow,
)

EFFECTS = {"one_big_face": 0.35, "short_text": 0.30, "title_has_number": 0.35, "high_contrast": 0.30}
NOISE = 0.50
NICHES = ["startups e build in public", "vida universitária e vlogs"]
TOPICS = ["investir", "bolo", "celular", "inglês", "Minecraft", "economizar", "frango", "notebook"]


def effect_flags(features: dict) -> dict:
    return {
        "one_big_face": features["face_count"] == 1 and features["face_area"] >= 0.12,
        "short_text": 1 <= features["text_words"] <= 3,
        "title_has_number": bool(features["title_has_number"]),
        "high_contrast": features["contrast"] >= 0.25,
    }


def fake_title(rng: random.Random) -> str:
    topic = rng.choice(TOPICS)
    if rng.random() < 0.4:
        base = f"{rng.randint(3, 15)} dicas sobre {topic}"
    else:
        base = rng.choice([f"Tudo sobre {topic}", f"Meu jeito de falar de {topic}", f"Testei {topic}"])
    if rng.random() < 0.25:
        base += "?"
    if rng.random() < 0.3:
        base += rng.choice([" #viral", " #dicas", f" #{topic.lower()}"])
    return base


def fake_thumbnail(rng: random.Random) -> dict:
    faces = rng.choices([0, 1, 2, 3], weights=[3, 5, 1.5, 0.5])[0]
    words = rng.choices([0, rng.randint(1, 3), rng.randint(4, 10)], weights=[2, 4, 4])[0]
    features = {
        "brightness": rng.uniform(0.2, 0.8),
        "contrast": rng.uniform(0.1, 0.35),
        "saturation": rng.uniform(0.1, 0.9),
        "colorfulness": rng.uniform(0.05, 0.5),
        "edge_density": rng.uniform(0.02, 0.3),
        "face_count": faces,
        "face_area": rng.uniform(0.03, 0.35) if faces else 0.0,
        "face_x": rng.uniform(0.2, 0.8) if faces else 0.5,
        "face_y": rng.uniform(0.2, 0.8) if faces else 0.5,
        "mouth_open": rng.random() if faces else 0.0,
        "smile": rng.random() if faces else 0.0,
        "text_words": words,
        "text_blocks": min(words, rng.randint(1, 3)),
        "text_area": min(words * 0.03, 0.4),
        "text_y": rng.uniform(0.1, 0.9) if words else 0.5,
    }
    return features | {f"style_{key}": int(rng.random() < 0.2) for key in style_labels()}


def generate(n_channels: int = 200, per_channel: int = 50, seed: int = 42) -> int:
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)
    now = utcnow()
    centers = np_rng.normal(size=(8, EMBEDDING_DIM))
    channels, videos, stats, thumbs, titles = [], [], [], [], []
    for c in range(n_channels):
        channel_id = f"SYN{c:05d}"
        subscribers = int(10 ** rng.uniform(3, 6.5))
        normal = max(50.0, subscribers * 10 ** rng.uniform(-1.3, -0.4))
        channels.append(
            dict(id=channel_id, title=f"Canal sintético {c}", subscribers=subscribers,
                 niche=NICHES[c % len(NICHES)], language="pt-BR", fetched_at=now)
        )
        first = rng.uniform(380, 700)
        step = (first - 5) / per_channel
        for v in range(per_channel):
            video_id = f"s{c:04d}v{v:03d}"
            published = now - timedelta(days=first - v * step, hours=rng.randint(0, 23))
            title = fake_title(rng)
            tfeat = title_features(title)
            thumb = fake_thumbnail(rng)
            flags = effect_flags(thumb | tfeat)
            lift = sum(EFFECTS[name] for name, on in flags.items() if on)
            # centraliza para a mediana dos multiplicadores ficar perto de 1
            log_multiplier = lift - 0.5 + rng.gauss(0, NOISE)
            views = int(normal * math.exp(log_multiplier))
            videos.append(
                dict(id=video_id, channel_id=channel_id, title=title, description="", hashtags=[],
                     tags=[], duration_s=rng.randint(200, 2400), category_id=rng.choice(["22", "27", "28"]),
                     published_at=published, thumbnail_url="", changed=False, fetched_at=now)
            )
            stats.append(
                dict(video_id=video_id, collected_at=now, collected_on=now.date(), views=views,
                     likes=int(views * rng.uniform(0.02, 0.08)), comments=int(views * rng.uniform(0.001, 0.01)))
            )
            vector = centers[rng.randrange(8)] + np_rng.normal(scale=0.7, size=EMBEDDING_DIM)
            vector /= np.linalg.norm(vector)
            thumbs.append(dict(video_id=video_id, extractor_version="synthetic",
                               features=thumb, embedding=vector.astype(np.float32)))
            titles.append(dict(video_id=video_id, extractor_version="synthetic",
                               features=tfeat | {"text_title_overlap": rng.random() if thumb["text_words"] else 0.0}))
    with session_scope(SYNTHETIC) as db:
        for table in (Evaluation, Pattern, DerivedMetric, ThumbFeatures, TitleFeatures, VideoStat, Video, Channel):
            db.execute(delete(table))
        for table, data in ((Channel, channels), (Video, videos), (VideoStat, stats),
                            (ThumbFeatures, thumbs), (TitleFeatures, titles)):
            db.execute(insert(table), data)
    return len(videos)
