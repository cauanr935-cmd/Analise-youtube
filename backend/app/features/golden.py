"""Gabarito humano de thumbnails (imagens suas) e comparação com o extrator."""

import json
from pathlib import Path

from app.config import get_settings
from app.features.schema import style_labels

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


def golden_dir() -> Path:
    path = get_settings().data_dir / "golden"
    path.mkdir(parents=True, exist_ok=True)
    return path


def labels_path() -> Path:
    return golden_dir() / "labels.json"


def read_labels() -> dict:
    return json.loads(labels_path().read_text()) if labels_path().exists() else {}


def save_label(name: str, label: dict) -> None:
    labels = read_labels()
    labels[name] = label
    labels_path().write_text(json.dumps(labels, indent=1, ensure_ascii=False))


def images() -> list[str]:
    return sorted(p.name for p in golden_dir().iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)


def compare(labels: dict, predictions: dict) -> dict:
    """Acerto por atributo, com o mínimo exigido pela SPEC."""
    checks = {
        "face_count": (lambda h, p: min(h["face_count"], 3) == min(p["face_count"], 3), 0.90),
        "has_text": (lambda h, p: bool(h["has_text"]) == (p["text_words"] > 0), 0.90),
    }
    for key in style_labels():
        name = f"style_{key}"
        checks[name] = (lambda h, p, n=name: bool(h.get(n)) == bool(p[n]), 0.75)
    report = {}
    for name, (matches, minimum) in checks.items():
        pairs = [(labels[i], predictions[i]) for i in labels if i in predictions]
        accuracy = sum(matches(h, p) for h, p in pairs) / len(pairs) if pairs else None
        report[name] = {
            "accuracy": accuracy,
            "minimum": minimum,
            "n": len(pairs),
            "approved": accuracy is not None and accuracy >= minimum,
        }
    return report
