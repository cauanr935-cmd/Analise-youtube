"""Ponto único de extração: coleta, gabarito e avaliador usam este código."""

import io

import numpy as np
from PIL import Image

from app.features.title import text_title_overlap, title_features

EXTRACTOR_VERSION = "1.1"


class VisionUnavailable(RuntimeError):
    pass


def load_rgb(data: bytes) -> np.ndarray:
    return np.array(Image.open(io.BytesIO(data)).convert("RGB"))


def extract_thumbnail(data: bytes, style: bool = True) -> tuple[dict, list[float] | None, str]:
    """Devolve (atributos, embedding, texto lido). A imagem não é gravada.

    Com style=False o SigLIP não é carregado: sem atributos de estilo e sem embedding.
    atributos["layout"] traz posições para o diagnóstico; quem grava no banco remove.
    """
    try:
        from app.features.color import color_features
        from app.features.face import face_features
        from app.features.layout import measure
        from app.features.ocr import ocr_features

        rgb = load_rgb(data)
        text_part, text, blocks = ocr_features(rgb)
        face_part, faces = face_features(rgb)
        features = color_features(rgb) | face_part | text_part
        embedding = None
        if style:
            from app.features.siglip import analyze_image

            style_part, embedding = analyze_image(rgb)
            features |= style_part
        features["layout"] = measure(rgb, blocks, faces)
        return features, embedding, text
    except ImportError as error:
        raise VisionUnavailable(
            f"Biblioteca de visão ausente ({error.name}). Rode: pip install -e '.[vision]'"
        ) from error


__all__ = ["EXTRACTOR_VERSION", "extract_thumbnail", "title_features", "text_title_overlap"]
