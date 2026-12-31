"""Compara famílias de modelos e conjuntos de atributos para o modelo final.

Seleção: validação cruzada em 5 partes, sem canal repetido entre treino e validação.
Teste final: canais nunca usados na seleção e só o período mais recente (mesma regra de train.py).
"""

import json
import math
import warnings

import lightgbm as lgb
import numpy as np
from scipy.stats import spearmanr
from sklearn.decomposition import PCA
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import ExtraTreesRegressor, RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.neighbors import KNeighborsRegressor
from sklearn.preprocessing import StandardScaler
from sqlalchemy import select

from app.config import get_settings
from app.dataset import load_rows
from app.db import session_scope
from app.features import siglip
from app.features.schema import CONTEXT_KEYS, TITLE_KEYS, thumb_keys
from app.gate import require_derived
from app.model.scoring import pairwise_accuracy
from app.model.train import split
from app.models import TitleFeatures, Video

VIRAL = math.log(2)
CATEGORICAL = ("category", "niche", "language")
CONTEXT = CONTEXT_KEYS + ["age_days"]
FEATURE_SETS = {
    "contexto": (CONTEXT, ()),
    "contexto+título": (CONTEXT + TITLE_KEYS, ()),
    "atributos": (CONTEXT + TITLE_KEYS + thumb_keys() + ["text_title_overlap"], ()),
    "atributos+embeddings": (CONTEXT + TITLE_KEYS + thumb_keys() + ["text_title_overlap"], ("thumb", "title")),
}


def backfill_title_embeddings(schema: str, batch: int = 64) -> int:
    require_derived(schema)
    with session_scope(schema) as db:
        pending = db.execute(
            select(Video.id, Video.title).join(TitleFeatures).where(TitleFeatures.embedding.is_(None))
        ).all()
    if not pending:
        return 0
    torch, model, processor = siglip._model()
    for start in range(0, len(pending), batch):
        chunk = pending[start : start + batch]
        inputs = processor(text=[t.lower() for _, t in chunk], padding="max_length", max_length=64,
                           truncation=True, return_tensors="pt")
        with torch.no_grad():
            output = model.get_text_features(**inputs)
        vectors = siglip._unit(getattr(output, "pooler_output", output))
        with session_scope(schema) as db:
            for (video_id, _), vector in zip(chunk, vectors, strict=True):
                db.get(TitleFeatures, video_id).embedding = vector.tolist()
    return len(pending)


def load(schema: str) -> list[dict]:
    rows = load_rows(schema, with_embeddings=True)
    with session_scope(schema) as db:
        titles = dict(db.execute(select(TitleFeatures.video_id, TitleFeatures.embedding)).all())
    for row in rows:
        row["thumb_emb"] = row.pop("embedding")
        row["title_emb"] = titles.get(row["video_id"])
    return [r for r in rows if r["thumb_emb"] is not None and r["title_emb"] is not None]


def design(train: list[dict], test: list[dict], feature_set: str, scaled: bool) -> tuple:
    """Monta as matrizes; tudo que se ajusta (códigos, PCA, escala) só vê o treino."""
    keys, embeddings = FEATURE_SETS[feature_set]
    blocks_train, blocks_test = [], []
    for key in keys:
        if key in CATEGORICAL:
            values = sorted({r[key] for r in train})
            if scaled:  # one-hot para modelos lineares e de distância
                blocks_train.append(np.array([[r[key] == v for v in values] for r in train], float))
                blocks_test.append(np.array([[r[key] == v for v in values] for r in test], float))
                continue
            code = {v: i for i, v in enumerate(values)}
            blocks_train.append(np.array([[code[r[key]]] for r in train], float))
            blocks_test.append(np.array([[code.get(r[key], -1)] for r in test], float))
        else:
            blocks_train.append(np.array([[r[key]] for r in train], float))
            blocks_test.append(np.array([[r[key]] for r in test], float))
    x, z = np.hstack(blocks_train), np.hstack(blocks_test)
    for name in embeddings:
        matrix = np.array([r[f"{name}_emb"] for r in train], float)
        pca = PCA(n_components=24, random_state=7).fit(matrix)
        x = np.hstack([x, pca.transform(matrix)])
        z = np.hstack([z, pca.transform(np.array([r[f"{name}_emb"] for r in test], float))])
    imputer = SimpleImputer(strategy="median", keep_empty_features=True).fit(x)
    x, z = imputer.transform(x), imputer.transform(z)
    if scaled:
        scaler = StandardScaler().fit(x)
        x, z = scaler.transform(x), scaler.transform(z)
    return x, z


def boosted(objective: str, **extra):
    return lambda: lgb.LGBMRegressor(
        objective=objective, learning_rate=0.02, n_estimators=400, num_leaves=15, min_child_samples=60,
        colsample_bytree=0.8, subsample=0.8, subsample_freq=1, reg_lambda=1.0, random_state=7,
        deterministic=True, verbosity=-1, **extra,
    )


# nome: (fábrica, usa escala, é classificador)
MODELS = {
    "referência (todo vídeo é normal)": (lambda: DummyRegressor(strategy="constant", constant=0.0), False, False),
    "regressão linear (ridge)": (lambda: Ridge(alpha=100.0), True, False),
    "regressão logística": (lambda: LogisticRegression(C=0.01, max_iter=5000, class_weight="balanced"), True, True),
    "KNN (k=50)": (lambda: KNeighborsRegressor(n_neighbors=50, weights="distance"), True, False),
    "random forest": (lambda: RandomForestRegressor(n_estimators=500, min_samples_leaf=20, max_features=0.3,
                                                    random_state=7, n_jobs=-1), False, False),
    "random forest (classificador)": (lambda: RandomForestClassifier(
        n_estimators=500, min_samples_leaf=20, class_weight="balanced_subsample", random_state=7, n_jobs=-1),
        False, True),
    "extra trees": (lambda: ExtraTreesRegressor(n_estimators=500, min_samples_leaf=20, max_features=0.5,
                                                random_state=7, n_jobs=-1), False, False),
    "LightGBM mediana": (boosted("quantile", alpha=0.5), False, False),
    "LightGBM huber": (boosted("huber"), False, False),
}


def fit_predict(train, test, model_name: str, feature_set: str) -> np.ndarray:
    factory, scaled, classifier = MODELS[model_name]
    x, z = design(train, test, feature_set, scaled)
    y = np.array([r["log_multiplier"] for r in train])
    model = factory().fit(x, (y >= VIRAL).astype(int) if classifier else y)
    return model.predict_proba(z)[:, 1] if classifier else model.predict(z)


def threshold_for_f1(label: np.ndarray, score: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(label, score)
    f1 = 2 * precision[:-1] * recall[:-1] / np.maximum(precision[:-1] + recall[:-1], 1e-9)
    return float(thresholds[np.argmax(f1)])


def metrics(rows: list[dict], score: np.ndarray, classifier: bool, threshold: float) -> dict:
    y = np.array([r["log_multiplier"] for r in rows])
    groups = np.array([r["channel_id"] for r in rows])
    label = y >= VIRAL
    both = 0 < label.sum() < len(label)
    picked = score >= threshold
    hits = int((picked & label).sum())
    precision = hits / max(int(picked.sum()), 1)
    recall = hits / max(int(label.sum()), 1)
    top = np.argsort(-score, kind="stable")[: max(len(y) // 10, 1)]
    constant = np.ptp(score) == 0
    return {
        "n": len(rows),
        "base_rate": float(label.mean()),
        "pairwise": pairwise_accuracy(y, score, groups),
        "auc": float(roc_auc_score(label, score)) if both else 0.5,
        "pr_auc": float(average_precision_score(label, score)) if both else float(label.mean()),
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / max(precision + recall, 1e-9),
        "precision_top10": float(label[top].mean()),
        "spearman": 0.0 if constant else float(spearmanr(y, score).statistic),
        "mae_log": None if classifier else float(np.abs(y - score).mean()),
    }


def bootstrap_pairwise(rows: list[dict], score: np.ndarray, rounds: int = 1000) -> list[float]:
    """Intervalo de 95% reamostrando canais inteiros."""
    y = np.array([r["log_multiplier"] for r in rows])
    groups = np.array([r["channel_id"] for r in rows])
    index = {g: np.flatnonzero(groups == g) for g in np.unique(groups)}
    rng = np.random.default_rng(7)
    values = []
    for _ in range(rounds):
        chosen = rng.choice(list(index), len(index))
        idx = np.concatenate([index[g] for g in chosen])
        labels = np.concatenate([np.full(len(index[g]), i) for i, g in enumerate(chosen)])
        values.append(pairwise_accuracy(y[idx], score[idx], labels))
    return [float(np.quantile(values, q)) for q in (0.025, 0.975)]


def run(schema: str) -> dict:
    require_derived(schema)
    warnings.filterwarnings("ignore")
    rows = load(schema)
    train_rows, calib_rows, test_rows = split(rows)
    holdout = {r["channel_id"] for r in test_rows}
    dev = [r for r in rows if r["channel_id"] not in holdout]
    groups = np.array([r["channel_id"] for r in dev])
    folds = list(GroupKFold(5).split(dev, groups=groups))
    final_train = train_rows + calib_rows

    results = []
    for feature_set in FEATURE_SETS:
        for name, (_, _, classifier) in MODELS.items():
            if name.startswith("referência") and feature_set != "contexto":
                continue
            oof = np.zeros(len(dev))
            per_fold = []
            for train_idx, test_idx in folds:
                part = [dev[i] for i in test_idx]
                score = fit_predict([dev[i] for i in train_idx], part, name, feature_set)
                oof[test_idx] = score
                per_fold.append(metrics(part, score, classifier, np.inf))
            label = np.array([r["log_multiplier"] >= VIRAL for r in dev])
            threshold = threshold_for_f1(label, oof)
            cv = metrics(dev, oof, classifier, threshold)
            for key in ("pairwise", "auc"):  # média das partes: escalas de partes diferentes não se misturam
                cv[key] = float(np.mean([f[key] for f in per_fold]))
                cv[f"{key}_std"] = float(np.std([f[key] for f in per_fold]))
            score = fit_predict(final_train, test_rows, name, feature_set)
            test = metrics(test_rows, score, classifier, threshold)
            test["pairwise_ci95"] = bootstrap_pairwise(test_rows, score)
            results.append({"model": name, "features": feature_set, "cv": cv, "test": test})
            print(f"{name:34} {feature_set:22} cv: pares {cv['pairwise']:.3f} auc {cv['auc']:.3f} | "
                  f"teste: pares {test['pairwise']:.3f} auc {test['auc']:.3f} P {test['precision']:.2f} "
                  f"R {test['recall']:.2f}", flush=True)

    real = [r for r in results if not r["model"].startswith("referência")]
    best = max(real, key=lambda r: r["cv"]["pairwise"] + r["cv"]["auc"])
    report = {
        "schema": schema, "rows": len(rows), "channels": len({r["channel_id"] for r in rows}),
        "dev": len(dev), "holdout": len(test_rows), "results": results,
        "best_by_cv": {"model": best["model"], "features": best["features"]},
    }
    path = get_settings().data_dir / "experiments.json"
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print("MELHOR NA VALIDAÇÃO:", best["model"], "|", best["features"], f"| {len(rows)} vídeos")
    return report


if __name__ == "__main__":
    print("embeddings de título preenchidos:", backfill_title_embeddings("public"), flush=True)
    run("public")
