"""Views esperadas em 30, 90 e 365 dias, e aspectos associados a render acima do normal.

Ainda não há histórico longo de cada vídeo. A curva de acúmulo compara, dentro do mesmo canal,
vídeos de idades diferentes (efeito fixo por canal). Por isso é uma estimativa: canal que cresceu
ou mudou de assunto distorce a curva.
"""

import math
import re
from dataclasses import dataclass
from datetime import datetime
from statistics import median
from zoneinfo import ZoneInfo

import numpy as np
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on

from app.db import session_scope
from app.gate import require_derived
from app.models import Channel, Video, VideoStat, utcnow

HORIZONS = (30, 90, 365)
KNOTS = (3, 7, 30, 90, 365, 1500)  # idades em dias; entre elas, interpolação em log(idade)
RECENT = 30  # vídeos anteriores que definem o normal do canal
MIN_CHANNEL = 5
OWN_SPREAD = 15  # a partir daqui a faixa usa só o próprio canal
MIN_VIDEOS, MIN_CHANNELS = 100, 20
LOCAL = ZoneInfo("America/Sao_Paulo")
WEEKDAYS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
THEMES = {
    "vlog e rotina": r"vlog|rotina|um dia|dia (na|comigo)|semana",
    "faculdade e estudos": r"faculdade|universi|estud|provas?\b|calour|vestibular|intercâmbio",
    "startup e negócios": r"startup|empreend|empresa|neg[oó]cio|founder|saas|cliente|faturar|vend",
    "tecnologia e programação": r"program|dev\b|c[oó]digo|software|intelig[eê]ncia artificial|\bia\b|tech",
    "carreira e trabalho": r"est[aá]gio|emprego|trabalh|carreira|sal[aá]rio|entrevista|curr[ií]culo",
    "morar sozinho e mudança": r"morar|morando|mudan[cç]a|apartamento|\bap[eê]\b",
}


@dataclass
class Item:
    channel_id: str
    published_at: datetime
    age: float
    views: int
    title: str = ""
    duration_s: int = 600
    hashtags: int = 0
    description: int = 0


def basis(age: float) -> list[float]:
    x = math.log(min(max(age, KNOTS[0]), KNOTS[-1]))
    knots = [math.log(k) for k in KNOTS]
    return [float(v) for v in (np.interp(x, knots, row) for row in np.eye(len(knots)))]


@dataclass
class Curve:
    values: list[float]  # log relativo de views em cada nó

    def at(self, age: float) -> float:
        return float(np.dot(basis(age), self.values))

    def factor(self, start: float, end: float) -> float:
        return math.exp(self.at(end) - self.at(start))


def fit_curve(items: list[Item]) -> Curve:
    by_channel: dict[str, list[int]] = {}
    for i, item in enumerate(items):
        by_channel.setdefault(item.channel_id, []).append(i)
    x = np.array([basis(v.age) for v in items])
    y = np.array([math.log(max(v.views, 1)) for v in items])
    for index in by_channel.values():
        x[index] -= x[index].mean(axis=0)
        y[index] -= y[index].mean()
    coef = np.linalg.lstsq(x, y, rcond=None)[0]
    seen = np.array([basis(v.age) for v in items]).max(axis=0) > 0  # nós com algum vídeo por perto
    position = np.log(KNOTS)
    coef = np.interp(position, position[seen], coef[seen])
    # views acumuladas não diminuem com o tempo
    return Curve([float(v) for v in np.maximum.accumulate(coef - coef[0])])


def normal_at_30(videos: list[Item], curve: Curve) -> tuple[float, list[float]] | None:
    """Mediana das views dos vídeos recentes levadas para 30 dias, e a dispersão em torno dela."""
    recent = sorted((v for v in videos if v.age >= 7), key=lambda v: v.published_at)[-RECENT:]
    if len(recent) < MIN_CHANNEL:
        return None
    adjusted = [max(v.views, 1) * curve.factor(v.age, 30) for v in recent]
    normal = float(median(adjusted))
    return normal, [value / normal for value in adjusted]


def pooled_ratios(channels: dict[str, list[Item]], curve: Curve) -> list[float]:
    return [r for videos in channels.values() if (n := normal_at_30(videos, curve)) for r in n[1]]


def forecast(normal30: float, ratios: list[float], curve: Curve) -> list[dict]:
    low, mid, high = np.quantile(ratios, (0.1, 0.5, 0.9))
    out = []
    for days in HORIZONS:
        base = normal30 * curve.factor(30, days)
        out.append({"days": days, "low": round(base * low), "mid": round(base * mid),
                    "high": round(base * high)})
    return out


def load_items(schema: str, now: datetime | None = None) -> tuple[dict[str, list[Item]], dict]:
    require_derived(schema)
    now = now or utcnow()
    latest = (
        select(VideoStat).ext(distinct_on(VideoStat.video_id))
        .order_by(VideoStat.video_id, VideoStat.collected_at.desc()).subquery()
    )
    query = select(
        Video.channel_id, Video.published_at, Video.title, Video.duration_s, Video.hashtags,
        Video.description, latest.c.views, latest.c.collected_at,
    ).join(latest, latest.c.video_id == Video.id).where(latest.c.views.is_not(None))
    channels: dict[str, list[Item]] = {}
    with session_scope(schema) as db:
        for r in db.execute(query):
            age = (r.collected_at - r.published_at).total_seconds() / 86400
            channels.setdefault(r.channel_id, []).append(Item(
                r.channel_id, r.published_at, age, r.views, r.title, r.duration_s,
                len(r.hashtags), len(r.description),
            ))
        subscribers = dict(db.execute(select(Channel.id, Channel.subscribers)).all())
    return channels, subscribers


def build(channels: dict[str, list[Item]]) -> Curve:
    return fit_curve([v for videos in channels.values() if len(videos) >= MIN_CHANNEL for v in videos])


def horizons(schema: str, channel_id: str | None, typical_views: float | None) -> dict | None:
    """Sem canal, `typical_views` é lido como o que um vídeo seu costuma ter no 1º mês."""
    channels, _ = load_items(schema)
    if not any(len(v) >= MIN_CHANNEL for v in channels.values()):
        return None
    curve = build(channels)
    if channel_id:
        found = normal_at_30(channels.get(channel_id, []), curve)
        if not found:
            return None
        normal, ratios = found
        own = len(ratios) >= OWN_SPREAD
        ratios = ratios if own else pooled_ratios(channels, curve)
    elif typical_views:
        normal, ratios, own = float(typical_views), pooled_ratios(channels, curve), False
    else:
        return None
    return {
        "points": forecast(normal, ratios, curve),
        "own_channel_spread": own,
        "growth": {"d90": curve.factor(30, 90), "d365": curve.factor(30, 365)},
    }


def aspects(item: Item, previous: datetime | None) -> dict[str, str]:
    local = item.published_at.astimezone(LOCAL)
    minutes = item.duration_s / 60
    found = {
        "Duração": "até 8 min" if minutes < 8 else "8 a 15 min" if minutes < 15
        else "15 a 30 min" if minutes < 30 else "30 min ou mais",
        "Dia da semana": WEEKDAYS[local.weekday()],
        "Horário (Brasília)": "0h às 12h" if local.hour < 12 else "12h às 18h" if local.hour < 18
        else "18h às 24h",
        "Descrição": "curta (até 300 letras)" if item.description <= 300
        else "média" if item.description <= 1000 else "longa (mais de 1.000)",
        "Hashtags": "nenhuma" if not item.hashtags else "1 a 3" if item.hashtags <= 3 else "4 ou mais",
    }
    if previous:
        days = (item.published_at - previous).days
        found["Intervalo desde o vídeo anterior"] = (
            "até 3 dias" if days <= 3 else "4 a 10 dias" if days <= 10
            else "11 a 30 dias" if days <= 30 else "mais de 30 dias")
    for theme, pattern in THEMES.items():
        found[f"Tema: {theme}"] = "sim" if re.search(pattern, item.title, re.I) else "não"
    return found


def performance(channels: dict[str, list[Item]], curve: Curve) -> list[tuple[str, float, dict]]:
    """(canal, log do desempenho frente ao normal do canal na mesma idade, aspectos)."""
    out = []
    for channel_id, videos in channels.items():
        ordered = sorted(videos, key=lambda v: v.published_at)
        mature = [(i, v) for i, v in enumerate(ordered) if v.age >= 14]
        if len(mature) < MIN_CHANNEL:
            continue
        values = [math.log(max(v.views, 1)) - curve.at(v.age) for _, v in mature]
        center = median(values)
        for (index, video), value in zip(mature, values, strict=True):
            previous = ordered[index - 1].published_at if index else None
            out.append((channel_id, value - center, aspects(video, previous)))
    return out


def factors(schema: str, samples: int = 400) -> list[dict]:
    """Mediana de cada nível, com intervalo de 95% reamostrando canais inteiros."""
    channels, _ = load_items(schema)
    if not channels:
        return []
    rows = performance(channels, build(channels))
    levels: dict[tuple[str, str], dict[str, list[float]]] = {}
    for channel_id, value, found in rows:
        for name, level in found.items():
            if not (name.startswith("Tema:") and level == "não"):
                levels.setdefault((name, level), {}).setdefault(channel_id, []).append(value)
    rng = np.random.default_rng(7)
    out = []
    for (name, level), groups in levels.items():
        values = [v for g in groups.values() for v in g]
        if len(values) < MIN_VIDEOS or len(groups) < MIN_CHANNELS:
            continue
        parts = [np.array(g) for g in groups.values()]
        boots = [np.median(np.concatenate([parts[i] for i in rng.integers(0, len(parts), len(parts))]))
                 for _ in range(samples)]
        low, high = np.quantile(boots, (0.025, 0.975))
        # vale só se o intervalo exclui o normal e as duas metades dos canais concordam
        halves = [[v for i, g in enumerate(groups.values()) if i % 2 == h for v in g] for h in (0, 1)]
        same_side = median(halves[0]) * median(halves[1]) > 0
        out.append({
            "aspect": name, "level": level, "effect": math.exp(median(values)) - 1,
            "low": math.exp(low) - 1, "high": math.exp(high) - 1,
            "videos": len(values), "channels": len(groups),
            "reliable": bool((low > 0 or high < 0) and same_side),
        })
    return sorted(out, key=lambda f: (not f["reliable"], -abs(f["effect"])))
