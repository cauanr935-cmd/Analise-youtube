"""Padrões: comparação sempre dentro do mesmo canal, bootstrap por canal e Benjamini-Hochberg.

Um padrão só é publicado se: q < 0,01 e IC sem cruzar o zero na descoberta; 100 vídeos de 20 canais;
mesmo sentido nos 30% de canais separados para confirmação. Um par só entra se cada parte ainda
acrescentar algo na presença da outra.
"""

import hashlib
import itertools
import math
from dataclasses import dataclass

import numpy as np
from scipy import stats
from sklearn.cluster import KMeans
from sqlalchemy import delete, select

from app.dataset import load_rows
from app.db import session_scope
from app.features.schema import style_labels
from app.gate import require_derived
from app.models import Pattern

MIN_VIDEOS = 100
MIN_CHANNELS = 20
ALPHA = 0.01  # FDR; com 0,05 passavam efeitos nulos na base sintética
BOOTSTRAP = 1000
CONFIRM_SHARE = 0.3


# Atributos que só fazem sentido numa parte da base: a comparação fica restrita a ela, senão
# "boca aberta" herdaria o efeito de simplesmente ter um rosto.
POPULATIONS = {
    "mouth_open": lambda r: r["face_count"] > 0,
    "text_repeats_title": lambda r: r["text_words"] > 0,
}


def atoms() -> dict:
    """assinatura -> (grupo, nome, regra)."""
    base = {
        "one_big_face": ("thumb", "1 rosto grande", lambda r: r["face_count"] == 1 and r["face_area"] >= 0.12),
        "many_faces": ("thumb", "2 ou mais rostos", lambda r: r["face_count"] >= 2),
        "no_face": ("thumb", "sem rosto", lambda r: r["face_count"] == 0),
        "mouth_open": ("thumb", "boca aberta", lambda r: r["face_count"] > 0 and r["mouth_open"] >= 0.5),
        "short_text": ("thumb", "até 3 palavras na imagem", lambda r: 1 <= r["text_words"] <= 3),
        "long_text": ("thumb", "4 ou mais palavras na imagem", lambda r: r["text_words"] >= 4),
        "high_contrast": ("thumb", "alto contraste", lambda r: r["contrast"] >= 0.25),
        "bright": ("thumb", "imagem clara", lambda r: r["brightness"] >= 0.6),
        "saturated": ("thumb", "cores saturadas", lambda r: r["saturation"] >= 0.6),
        "title_has_number": ("title", "número no título", lambda r: bool(r["title_has_number"])),
        "title_is_question": ("title", "pergunta no título", lambda r: bool(r["title_is_question"])),
        "title_urgency": ("title", "urgência no título", lambda r: bool(r["title_urgency"])),
        "title_curiosity": ("title", "curiosidade no título", lambda r: bool(r["title_curiosity"])),
        "title_short": ("title", "título curto (até 40)", lambda r: r["title_len"] <= 40),
        "text_repeats_title": ("combo", "imagem repete o título", lambda r: r["text_title_overlap"] >= 0.8),
        "hashtags": ("hashtag", "usa hashtags", lambda r: r["hashtag_count"] > 0),
        "hashtag_generic": ("hashtag", "hashtag genérica", lambda r: r["hashtag_generic_count"] > 0),
        "hashtag_in_title": ("hashtag", "hashtag no título", lambda r: bool(r["hashtag_in_title"])),
    }
    for key, label in style_labels().items():
        base[f"style_{key}"] = ("thumb", label["name"], lambda r, k=f"style_{key}": bool(r[k]))
    return base


@dataclass
class Effect:
    diff: float
    ci_low: float
    ci_high: float
    p: float
    n_videos: int
    n_channels: int


def channel_diffs(y, mask, channels, n_channels, within=None):
    """Por canal: média do log do multiplicador com menos sem o atributo, e o peso de cada canal."""
    keep = np.ones(len(y), bool) if within is None else within
    inside, outside = mask & keep, ~mask & keep
    n1 = np.bincount(channels[inside], minlength=n_channels)
    n0 = np.bincount(channels[outside], minlength=n_channels)
    s1 = np.bincount(channels[inside], y[inside], minlength=n_channels)
    s0 = np.bincount(channels[outside], y[outside], minlength=n_channels)
    valid = (n1 > 0) & (n0 > 0)
    diff = s1[valid] / n1[valid] - s0[valid] / n0[valid]
    weight = 1 / (1 / n1[valid] + 1 / n0[valid])
    return diff, weight, int(n1.sum()), int((n1 > 0).sum())


def measure(y, mask, channels, n_channels, rng, within=None) -> Effect | None:
    diff, weight, n_videos, with_attr = channel_diffs(y, mask, channels, n_channels, within)
    if len(diff) < 5:
        return None
    mean = float(np.average(diff, weights=weight))
    samples = rng.integers(0, len(diff), (BOOTSTRAP, len(diff)))
    boot = (diff[samples] * weight[samples]).sum(1) / weight[samples].sum(1)
    se = float(boot.std(ddof=1)) or 1e-9
    p = float(2 * stats.t.sf(abs(mean / se), len(diff) - 1))
    low, high = np.percentile(boot, [2.5, 97.5])
    return Effect(mean, float(low), float(high), p, n_videos, with_attr)


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    order = np.argsort(p_values)
    n = len(p_values)
    ranked = np.asarray(p_values)[order] * n / np.arange(1, n + 1)
    q = np.minimum.accumulate(ranked[::-1])[::-1].clip(max=1)
    out = np.empty(n)
    out[order] = q
    return out.tolist()


def in_confirmation(channel_id: str) -> bool:
    return int(hashlib.sha256(channel_id.encode()).hexdigest(), 16) % 100 < CONFIRM_SHARE * 100


def find_patterns(rows: list[dict], seed: int = 0) -> list[dict]:
    if not rows:
        return []
    rng = np.random.default_rng(seed)
    ids, channels = np.unique([r["channel_id"] for r in rows], return_inverse=True)
    n = len(ids)
    y = np.array([r["log_multiplier"] for r in rows])
    held = np.array([in_confirmation(i) for i in ids])[channels]

    definitions = atoms()
    everyone = np.ones(len(rows), bool)
    populations = {
        k: np.array([POPULATIONS[k](r) for r in rows]) if k in POPULATIONS else everyone for k in definitions
    }
    masks = {k: np.array([rule(r) for r in rows]) for k, (_, _, rule) in definitions.items()}
    candidates = {k: (kind, name, masks[k], None) for k, (kind, name, _) in definitions.items()}
    for a, b in itertools.combinations(definitions, 2):
        both = masks[a] & masks[b]
        if definitions[a][0] != "hashtag" and definitions[b][0] != "hashtag" and both.sum() >= MIN_VIDEOS:
            name = f"{definitions[a][1]} + {definitions[b][1]}"
            candidates[f"{a}&{b}"] = ("pair", name, both, (a, b))
    with_vectors = [i for i, r in enumerate(rows) if r.get("embedding") is not None]
    if len(with_vectors) >= MIN_VIDEOS * 4:
        vectors = np.stack([rows[i]["embedding"] for i in with_vectors])
        labels = KMeans(n_clusters=8, n_init=4, random_state=seed).fit_predict(vectors)
        for cluster in range(8):
            mask = np.zeros(len(rows), bool)
            mask[np.array(with_vectors)[labels == cluster]] = True
            candidates[f"cluster{cluster}"] = ("cluster", f"grupo visual {cluster + 1}", mask, None)

    tested = []
    for signature, (kind, name, mask, parts) in candidates.items():
        pop = everyone
        for part in parts or (signature,):
            pop = pop & populations.get(part, everyone)
        mask = mask & pop
        effect = measure(y, mask, channels, n, rng, within=pop & ~held)
        if effect:
            tested.append((signature, kind, name, mask, pop, parts, effect))
    q_values = benjamini_hochberg([t[6].p for t in tested]) if tested else []

    published = []
    for (signature, kind, name, mask, pop, parts, found), q in zip(tested, q_values, strict=True):
        full = measure(y, mask, channels, n, rng, within=pop)
        confirm = measure(y, mask, channels, n, rng, within=pop & held)
        if not (
            q < ALPHA
            and found.ci_low * found.ci_high > 0
            and full.n_videos >= MIN_VIDEOS
            and full.n_channels >= MIN_CHANNELS
            and confirm
            and confirm.diff * found.diff > 0
        ):
            continue
        if parts and not all(
            _adds_value(y, masks[other], masks[base] & populations[other], channels, n, rng, found.diff)
            for base, other in (parts, parts[::-1])
        ):
            continue
        members = np.flatnonzero(mask)
        best = members[np.argsort(-y[members])][:4]
        published.append(
            {
                "signature": signature,
                "kind": kind,
                "name": name,
                "median_multiplier": float(math.exp(np.median(y[mask]))),
                "lift": float(math.exp(full.diff)),
                "ci_low": float(math.exp(full.ci_low)),
                "ci_high": float(math.exp(full.ci_high)),
                "n_videos": full.n_videos,
                "n_channels": full.n_channels,
                "examples": [rows[i]["video_id"] for i in best],
            }
        )
    return published


def _adds_value(y, added, base, channels, n, rng, direction) -> bool:
    effect = measure(y, added, channels, n, rng, within=base)
    return bool(effect and effect.p < 0.01 and effect.diff * direction > 0)


def run(schema: str) -> int:
    """Global e por recorte de nicho e tamanho de canal (vazio = todos)."""
    require_derived(schema)
    rows = load_rows(schema, with_embeddings=True)
    slices = [("", "", rows)]
    niches = sorted({r["niche"] for r in rows} - {""})
    slices += [(v, "", [r for r in rows if r["niche"] == v]) for v in niches]
    bands = sorted({r["size_band"] for r in rows})
    slices += [("", v, [r for r in rows if r["size_band"] == v]) for v in bands]
    total = 0
    with session_scope(schema) as db:
        custom = {
            signature: name
            for signature, name in db.execute(
                select(Pattern.signature, Pattern.custom_name).where(Pattern.custom_name.is_not(None))
            )
        }
        db.execute(delete(Pattern))
        for niche, band, subset in slices:
            for found in find_patterns(subset):
                db.add(
                    Pattern(niche=niche, size_band=band, custom_name=custom.get(found["signature"]), **found)
                )
                total += 1
    return total
