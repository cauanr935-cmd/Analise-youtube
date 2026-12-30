import json
from dataclasses import dataclass

import lightgbm as lgb
import numpy as np

from app.gate import require_derived
from app.model.train import QUANTILES, matrix, model_dir, predict_quantiles


@dataclass
class Predictor:
    boosters: list
    keys: list[str]
    codes: dict
    offset: float

    def quantiles(self, rows: list[dict]) -> np.ndarray:
        return predict_quantiles(self.boosters, matrix(rows, self.keys, self.codes), self.offset)

    def contributions(self, row: dict) -> dict[str, float]:
        """Valores SHAP do modelo central (cálculo nativo do LightGBM)."""
        values = self.boosters[1].predict(matrix([row], self.keys, self.codes), pred_contrib=True)[0]
        return dict(zip(self.keys, (float(v) for v in values[:-1]), strict=True))


def load_predictor(schema: str) -> Predictor | None:
    """Só existe `current` se o modelo passou nos mínimos."""
    require_derived(schema)
    folder = model_dir(schema) / "current"
    if not (folder / "meta.json").exists():
        return None
    meta = json.loads((folder / "meta.json").read_text())
    boosters = [lgb.Booster(model_file=folder / f"q{int(q * 100)}.txt") for q in QUANTILES]
    return Predictor(boosters, meta["keys"], meta["codes"], meta["offset"])
