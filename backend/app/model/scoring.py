"""Matemática comum ao treino e ao avaliador."""

import math

import numpy as np
from scipy.stats import norm

Z90 = float(norm.ppf(0.9))
VIEW_STEPS = [(100, "até 100"), (1_000, "100 a 1 mil"), (10_000, "1 mil a 10 mil"),
              (100_000, "10 mil a 100 mil"), (math.inf, "100 mil ou mais")]


def cdf(value: float, q10: float, q50: float, q90: float) -> float:
    """Normal de duas metades ajustada aos três quantis (no espaço do log)."""
    sigma = max((q50 - q10 if value < q50 else q90 - q50) / Z90, 1e-6)
    return float(norm.cdf((value - q50) / sigma))


def view_steps(normal: float, q10: float, q50: float, q90: float) -> list[dict]:
    out, previous = [], 0.0
    for limit, label in VIEW_STEPS:
        current = 1.0 if limit == math.inf else cdf(math.log(limit / normal), q10, q50, q90)
        out.append({"label": label, "chance": current - previous})
        previous = current
    return out


def pairwise_accuracy(y: np.ndarray, pred: np.ndarray, groups: np.ndarray) -> float:
    """Dados dois vídeos do mesmo canal, acertou qual rendeu mais? Empate de previsão vale meio."""
    hits = total = 0.0
    for group in np.unique(groups):
        idx = np.flatnonzero(groups == group)
        if len(idx) < 2:
            continue
        i, j = np.triu_indices(len(idx), 1)
        dy = y[idx][i] - y[idx][j]
        dp = pred[idx][i] - pred[idx][j]
        valid = dy != 0
        hits += (np.sign(dy[valid]) == np.sign(dp[valid])).sum() + 0.5 * (dp[valid] == 0).sum()
        total += valid.sum()
    return float(hits / total) if total else 0.5
