"""Comparador de pares: dados dois vídeos do mesmo canal, qual rendeu mais?

Regressão logística sobre a diferença dos atributos, treinada só com pares de idade parecida
(assim as views se comparam sem corrigir o tempo). O modelo final é uma lista de pesos: pontuar
uma opção é uma soma, sem GPU. Canais do teste final não entram no treino nem na escolha.
"""

import hashlib
import json

import joblib
import numpy as np
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on

from app.config import get_settings
from app.db import session_scope
from app.features.schema import TITLE_KEYS, thumb_keys
from app.gate import require_derived
from app.model.train import MIN_PAIRWISE, model_dir
from app.models import ThumbFeatures, TitleFeatures, Video, VideoStat, utcnow

MAX_AGE_GAP = 45  # dias entre os dois vídeos de um par
MIN_AGE = 14
ATTRIBUTES = TITLE_KEYS + thumb_keys() + ["text_title_overlap", "duration_log"]
# (atributos?, componentes por embedding, C)
CONFIGS = [(attrs, dims, c) for attrs, dims in ((True, 0), (True, 24), (True, 64), (False, 64))
           for c in (0.001, 0.01, 0.1)]


def load(schema: str) -> list[dict]:
    require_derived(schema)
    latest = (
        select(VideoStat).ext(distinct_on(VideoStat.video_id))
        .order_by(VideoStat.video_id, VideoStat.collected_at.desc()).subquery()
    )
    query = (
        select(Video.channel_id, Video.published_at, Video.duration_s, latest.c.views, latest.c.collected_at,
               ThumbFeatures.features, TitleFeatures.features, ThumbFeatures.embedding,
               TitleFeatures.embedding)
        .join(latest, latest.c.video_id == Video.id)
        .join(ThumbFeatures, ThumbFeatures.video_id == Video.id)
        .join(TitleFeatures, TitleFeatures.video_id == Video.id)
        .where(Video.changed.is_(False), latest.c.views.is_not(None))
        .order_by(Video.id)
    )
    rows = []
    with session_scope(schema) as db:
        for channel, published, duration, views, collected, thumb, title, thumb_emb, title_emb in db.execute(
            query
        ):
            age = (collected - published).total_seconds() / 86400
            if age < MIN_AGE or thumb_emb is None or title_emb is None:
                continue
            values = thumb | title | {"duration_log": float(np.log(duration))}
            rows.append({
                "channel": channel, "age": age, "y": float(np.log(max(views, 1))),
                "attrs": [float(values.get(k, np.nan)) for k in ATTRIBUTES],
                "thumb": np.asarray(thumb_emb, np.float32), "title": np.asarray(title_emb, np.float32),
            })
    return rows


# Fixado em 31/12/2026, antes de coletar os canais do teste final.
FROZEN = (True, 64, 0.01)
TEST_FILE = "teste-final-canais.txt"  # um ID por linha, em data_dir
MIN_TEST_CHANNELS = 40


def is_holdout(channel: str) -> bool:
    path = get_settings().data_dir / TEST_FILE
    if path.exists():
        return channel in set(path.read_text().split())
    return int(hashlib.sha256(f"model:{channel}".encode()).hexdigest(), 16) % 10 < 2


def pairs(rows: list[dict]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Por canal, os índices (i, j) dos pares comparáveis."""
    by_channel: dict[str, list[int]] = {}
    for index, row in enumerate(rows):
        by_channel.setdefault(row["channel"], []).append(index)
    out = {}
    for channel, index in by_channel.items():
        idx = np.array(index)
        i, j = np.triu_indices(len(idx), 1)
        a, b = idx[i], idx[j]
        age = np.array([r["age"] for r in rows])
        y = np.array([r["y"] for r in rows])
        keep = (np.abs(age[a] - age[b]) <= MAX_AGE_GAP) & (y[a] != y[b])
        if keep.any():
            out[channel] = (a[keep], b[keep])
    return out


class Transform:
    """Tudo que se ajusta aos dados (médias, escala, PCA) só vê o treino."""

    def __init__(self, rows: list[dict], attrs: bool, dims: int):
        self.attrs, self.dims = attrs, dims
        x = np.array([r["attrs"] for r in rows])
        self.mean = np.nan_to_num(np.nanmean(x, axis=0))
        x = np.where(np.isnan(x), self.mean, x)
        self.scale = np.where(x.std(axis=0) > 0, x.std(axis=0), 1.0)
        self.pca = {
            name: PCA(dims, random_state=7, whiten=True).fit(np.array([r[name] for r in rows]))
            for name in ("thumb", "title")
        } if dims else {}

    def __call__(self, rows: list[dict]) -> np.ndarray:
        blocks = []
        if self.attrs:
            x = np.array([r["attrs"] for r in rows])
            blocks.append((np.where(np.isnan(x), self.mean, x) - self.mean) / self.scale)
        for name, pca in self.pca.items():
            blocks.append(pca.transform(np.array([r[name] for r in rows])))
        return np.hstack(blocks)


def fit(rows: list[dict], attrs: bool, dims: int, c: float) -> tuple[Transform, np.ndarray]:
    transform = Transform(rows, attrs, dims)
    x = transform(rows)
    diffs, labels, weights = [], [], []
    for a, b in pairs(rows).values():
        d = x[a] - x[b]
        win = np.array([rows[i]["y"] > rows[j]["y"] for i, j in zip(a, b, strict=True)])
        diffs += [d, -d]
        labels += [win, ~win]
        weights += [np.full(len(a), 1 / len(a))] * 2  # cada canal pesa igual
    weights = np.concatenate(weights)
    model = LogisticRegression(C=c, fit_intercept=False, max_iter=3000)
    model.fit(np.vstack(diffs), np.concatenate(labels), sample_weight=weights * len(weights) / weights.sum())
    return transform, model.coef_[0]


def accuracy(rows: list[dict], score: np.ndarray) -> dict[str, tuple[float, int]]:
    """Por canal: (acertos, pares)."""
    out = {}
    for channel, (a, b) in pairs(rows).items():
        dy = np.array([rows[i]["y"] - rows[j]["y"] for i, j in zip(a, b, strict=True)])
        ds = score[a] - score[b]
        out[channel] = (float((np.sign(dy) == np.sign(ds)).sum() + 0.5 * (ds == 0).sum()), len(a))
    return out


def summarize(per_channel: dict[str, tuple[float, int]], rounds: int = 2000) -> dict:
    """Média dos canais (canal grande não domina) e intervalo de 95% reamostrando canais."""
    values = np.array([hits / n for hits, n in per_channel.values() if n >= 10])
    rng = np.random.default_rng(7)
    boots = values[rng.integers(0, len(values), (rounds, len(values)))].mean(axis=1)
    hits, total = map(sum, zip(*per_channel.values(), strict=True))
    return {
        "by_channel": float(values.mean()), "by_pair": hits / total,
        "ci95": [float(np.quantile(boots, q)) for q in (0.025, 0.975)],
        "channels": len(values), "pairs": total,
    }


def cross_validate(rows: list[dict], config: tuple) -> dict:
    groups = np.array([r["channel"] for r in rows])
    per_channel = {}
    for train_idx, test_idx in GroupKFold(5).split(rows, groups=groups):
        transform, weights = fit([rows[i] for i in train_idx], *config)
        part = [rows[i] for i in test_idx]
        per_channel |= accuracy(part, transform(part) @ weights)
    return summarize(per_channel)


def calibrate(rows: list[dict], config: tuple) -> float:
    """Quanto 1 ponto de diferença vale em log de views, medido em canais fora de cada treino."""
    groups = np.array([r["channel"] for r in rows])
    score = np.zeros(len(rows))
    for train_idx, test_idx in GroupKFold(5).split(rows, groups=groups):
        transform, weights = fit([rows[i] for i in train_idx], *config)
        score[test_idx] = transform([rows[i] for i in test_idx]) @ weights
    num = den = 0.0
    for a, b in pairs(rows).values():
        ds = score[a] - score[b]
        dy = np.array([rows[i]["y"] - rows[j]["y"] for i, j in zip(a, b, strict=True)])
        num += (ds * dy).mean()  # cada canal pesa igual
        den += (ds * ds).mean()
    return float(num / den)


def references(rows: list[dict], score: np.ndarray) -> dict[str, float]:
    """Pontuação média por canal; "" é a geral. É o "vídeo típico" contra o qual cada opção é medida."""
    by_channel: dict[str, list[float]] = {}
    for row, value in zip(rows, score, strict=True):
        by_channel.setdefault(row["channel"], []).append(float(value))
    means = {c: float(np.mean(v)) for c, v in by_channel.items() if len(v) >= 10}
    return means | {"": float(np.mean(list(means.values()) or score))}


def train(schema: str) -> dict:
    rows = load(schema)
    dev = [r for r in rows if not is_holdout(r["channel"])]
    test = [r for r in rows if is_holdout(r["channel"])]
    tried = []
    frozen = (get_settings().data_dir / TEST_FILE).exists()
    for attrs, dims, c in ([FROZEN] if frozen else CONFIGS):
        tried.append({"attributes": attrs, "dims": dims, "C": c, "cv": cross_validate(dev, (attrs, dims, c))})
        print(f"atributos={attrs!s:5} dims={dims:2} C={c:<5} validação={tried[-1]['cv']['by_channel']:.3f}",
              flush=True)
    best = max(tried, key=lambda t: t["cv"]["by_channel"])
    transform, weights = fit(dev, best["attributes"], best["dims"], best["C"])
    result = summarize(accuracy(test, transform(test) @ weights))  # o teste roda uma vez só
    approved = (best["cv"]["by_channel"] >= MIN_PAIRWISE and result["by_channel"] >= MIN_PAIRWISE
                and result["channels"] >= MIN_TEST_CHANNELS)
    report = {
        "trained_at": utcnow().isoformat(), "videos": len(rows), "dev": len(dev), "holdout": len(test),
        "tried": tried, "best": best, "test": result, "approved": approved, "frozen_test": frozen,
    }
    folder = model_dir(schema) / "pairwise"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    if approved:  # grava exatamente o modelo que foi testado
        save(folder, transform, weights, result["by_channel"],
             calibrate(dev, (best["attributes"], best["dims"], best["C"])),
             references(rows, transform(rows) @ weights))
    else:
        (folder / MODEL_FILE).unlink(missing_ok=True)
    return report


MODEL_FILE = "model.joblib"


def save(folder, transform: Transform, weights: np.ndarray, test_accuracy: float, beta: float,
         reference: dict[str, float]) -> None:
    # só dados, sem a classe: rodando como __main__, o pickle da classe não abriria no servidor
    joblib.dump({**vars(transform), "weights": weights, "accuracy": test_accuracy,
                 "beta": beta, "reference": reference}, folder / MODEL_FILE)


class Comparator:
    """Pontua opções; a maior pontuação é a que o modelo aposta que rende mais."""

    def __init__(self, data: dict):
        self.accuracy = data.pop("accuracy")
        self.weights = data.pop("weights")
        self.beta = data.pop("beta")
        self.reference = data.pop("reference")
        self.transform = Transform.__new__(Transform)
        vars(self.transform).update(data)

    def factor(self, score: float, channel_id: str | None) -> float:
        """Views esperadas em relação ao vídeo típico do canal (1.0 = igual)."""
        reference = self.reference.get(channel_id or "", self.reference[""])
        return float(np.exp(self.beta * (score - reference)))

    def scores(self, rows: list[dict]) -> list[float]:
        """rows: atributos pelo nome, mais os embeddings "thumb" e "title"."""
        prepared = [
            {"attrs": [float(r.get(k, np.nan)) for k in ATTRIBUTES],
             "thumb": np.asarray(r["thumb"], np.float32), "title": np.asarray(r["title"], np.float32)}
            for r in rows
        ]
        return (self.transform(prepared) @ self.weights).tolist()


def load_comparator(schema: str) -> Comparator | None:
    """None enquanto não houver comparador aprovado."""
    require_derived(schema)
    path = model_dir(schema) / "pairwise" / MODEL_FILE
    return Comparator(joblib.load(path)) if path.exists() else None


if __name__ == "__main__":
    out = train("public")
    print(json.dumps({k: v for k, v in out.items() if k != "tried"}, indent=1, ensure_ascii=False))
