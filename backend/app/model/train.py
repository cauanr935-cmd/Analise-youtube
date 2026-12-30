"""LightGBM quantílico sobre o log do multiplicador.

Separação: canais disjuntos entre treino (60%), calibração (20%) e teste (20%); o teste usa só o
período mais recente e o treino só o anterior. Curtidas e comentários não entram.
"""

import hashlib
import json
import math
import shutil
from datetime import datetime
from pathlib import Path

import lightgbm as lgb
import numpy as np
from sklearn.metrics import roc_auc_score

from app.config import get_settings
from app.dataset import load_rows
from app.features.schema import VARIANTS, model_keys
from app.gate import require_derived
from app.model.scoring import pairwise_accuracy
from app.models import utcnow

QUANTILES = (0.1, 0.5, 0.9)
CATEGORICAL = ("category", "niche", "language")
MIN_PAIRWISE = 0.58
MIN_AUC = 0.62
COVERAGE = (0.75, 0.85)
MIN_ROWS = 500


def encoders(rows: list[dict]) -> dict:
    return {
        key: {v: i for i, v in enumerate(sorted({r[key] for r in rows}))} for key in ("niche", "language")
    }


def matrix(rows: list[dict], keys: list[str], codes: dict) -> np.ndarray:
    return np.array(
        [[codes[k].get(r[k], -1) if k in codes else float(r[k]) for k in keys] for r in rows], dtype=float
    )


def split(rows: list[dict]) -> tuple[list, list, list]:
    def part(channel_id: str) -> str:
        bucket = int(hashlib.sha256(f"model:{channel_id}".encode()).hexdigest(), 16) % 10
        return "test" if bucket < 2 else "calib" if bucket < 4 else "train"

    dates = sorted(r["published_at"] for r in rows)
    cutoff: datetime = dates[int(len(dates) * 0.7)]
    train = [r for r in rows if part(r["channel_id"]) == "train" and r["published_at"] < cutoff]
    calib = [r for r in rows if part(r["channel_id"]) == "calib"]
    test = [r for r in rows if part(r["channel_id"]) == "test" and r["published_at"] >= cutoff]
    return train, calib, test


def fit(x, y, keys, quantile: float) -> lgb.Booster:
    params = {
        "objective": "quantile", "alpha": quantile, "learning_rate": 0.02, "num_leaves": 15,
        "min_data_in_leaf": 60, "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1,
        "lambda_l2": 1.0, "seed": 7, "deterministic": True, "verbosity": -1,
    }
    categorical = [k for k in CATEGORICAL if k in keys]
    data = lgb.Dataset(x, y, feature_name=keys, categorical_feature=categorical)
    return lgb.train(params, data, num_boost_round=400)


def predict_quantiles(boosters: list, x: np.ndarray, offset: float) -> np.ndarray:
    q = np.sort(np.column_stack([b.predict(x) for b in boosters]), axis=1)
    q[:, 0] -= offset
    q[:, 2] += offset
    q[:, 0] = np.minimum(q[:, 0], q[:, 1])
    q[:, 2] = np.maximum(q[:, 2], q[:, 1])
    return q


def conformal_offset(boosters, x, y) -> float:
    q = predict_quantiles(boosters, x, 0.0)
    error = np.maximum(q[:, 0] - y, y - q[:, 2])
    level = min(1.0, math.ceil((len(y) + 1) * 0.8) / len(y))
    return float(np.quantile(error, level))


def evaluate(rows: list[dict], q: np.ndarray) -> dict:
    y = np.array([r["log_multiplier"] for r in rows])
    groups = np.array([r["channel_id"] for r in rows])
    big = y >= math.log(2)
    return {
        "n": len(rows),
        "pairwise": pairwise_accuracy(y, q[:, 1], groups),
        "auc": float(roc_auc_score(big, q[:, 1])) if 0 < big.sum() < len(big) else 0.5,
        "coverage": float(((y >= q[:, 0]) & (y <= q[:, 2])).mean()),
    }


def gates(metrics: dict, context: dict) -> dict:
    # a referência "todo vídeo rende o normal" empata todos os pares (0,5) e tem AUC 0,5
    return {
        "pairwise": metrics["pairwise"] >= MIN_PAIRWISE and metrics["pairwise"] > max(0.5, context["pairwise"]),
        "auc": metrics["auc"] >= MIN_AUC,
        "coverage": COVERAGE[0] <= metrics["coverage"] <= COVERAGE[1],
    }


def model_dir(schema: str) -> Path:
    return get_settings().models_dir / schema


def train(schema: str) -> dict:
    require_derived(schema)
    rows = load_rows(schema)
    if len(rows) < MIN_ROWS:
        raise ValueError(f"Dados insuficientes: {len(rows)} vídeos (mínimo {MIN_ROWS}).")
    codes = encoders(rows)
    train_rows, calib_rows, test_rows = split(rows)
    y_train = np.array([r["log_multiplier"] for r in train_rows])
    y_calib = np.array([r["log_multiplier"] for r in calib_rows])
    variants, fitted, predictions = {}, {}, {}
    for variant in VARIANTS:
        keys = model_keys(variant)
        boosters = [fit(matrix(train_rows, keys, codes), y_train, keys, a) for a in QUANTILES]
        offset = conformal_offset(boosters, matrix(calib_rows, keys, codes), y_calib)
        predictions[variant] = predict_quantiles(boosters, matrix(test_rows, keys, codes), offset)
        variants[variant] = evaluate(test_rows, predictions[variant])
        fitted[variant] = (boosters, offset)

    breakdown = {}
    for field in ("niche", "size_band"):
        breakdown[field] = {}
        for value in sorted({r[field] for r in test_rows}):
            idx = [i for i, r in enumerate(test_rows) if r[field] == value]
            breakdown[field][value] = evaluate([test_rows[i] for i in idx], predictions["full"][idx])

    checks = gates(variants["full"], variants["context"])
    digest = hashlib.sha256(
        "".join(f"{r['video_id']}:{r['multiplier']:.6f};" for r in rows).encode()
    ).hexdigest()
    report = {
        "trained_at": utcnow().isoformat(),
        "schema": schema,
        "data_version": digest[:16],
        "rows": {"train": len(train_rows), "calib": len(calib_rows), "test": len(test_rows)},
        "variants": variants,
        "breakdown": breakdown,
        "checks": checks,
        "approved": all(checks.values()),
    }

    stamp = utcnow().strftime("%Y%m%d-%H%M%S-%f")
    target = model_dir(schema) / stamp
    target.mkdir(parents=True)
    boosters, offset = fitted["full"]
    for quantile, booster in zip(QUANTILES, boosters, strict=True):
        booster.save_model(target / f"q{int(quantile * 100)}.txt")
    (target / "meta.json").write_text(
        json.dumps({"keys": model_keys("full"), "codes": codes, "offset": offset}, ensure_ascii=False)
    )
    promoted = report["approved"] and _beats_current(schema, test_rows, variants["full"])
    report["promoted"] = promoted
    (target / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    if promoted:
        current = model_dir(schema) / "current"
        shutil.rmtree(current, ignore_errors=True)
        shutil.copytree(target, current)
    return report


def _beats_current(schema: str, test_rows: list[dict], metrics: dict) -> bool:
    """Substitui o modelo atual só se for melhor no mesmo conjunto de teste."""
    from app.model.predictor import load_predictor

    current = load_predictor(schema)
    if current is None:
        return True
    q = predict_quantiles(current.boosters, matrix(test_rows, current.keys, current.codes), current.offset)
    return metrics["pairwise"] > evaluate(test_rows, q)["pairwise"]
