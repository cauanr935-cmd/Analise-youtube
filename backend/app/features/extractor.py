"""Ponto único de extração: coleta, gabarito e avaliador usam este código."""

import io

import numpy as np
from PIL import Image

from app.features.title import text_title_overlap, title_features

EXTRACTOR_VERSION = "1.0"


class VisionUnavailable(RuntimeError):
    pass


def load_rgb(data: bytes) -> np.ndarray:
    return np.array(Image.open(io.BytesIO(data)).convert("RGB"))


def extract_thumbnail(data: bytes) -> tuple[dict, list[float] | None, str]:
    """Devolve (atributos, embedding, texto lido). A imagem não é gravada."""
    try:
        from app.features.color import color_features
        from app.features.face import face_features
        from app.features.ocr import ocr_features
        from app.features.siglip import analyze_image

        rgb = load_rgb(data)
        text_part, text = ocr_features(rgb)
        style, embedding = analyze_image(rgb)
        return color_features(rgb) | face_features(rgb) | text_part | style, embedding, text
    except ImportError as error:
        raise VisionUnavailable(
            f"Biblioteca de visão ausente ({error.name}). Rode: pip install -e '.[vision]'"
        ) from error


__all__ = ["EXTRACTOR_VERSION", "extract_thumbnail", "title_features", "text_title_overlap"]
