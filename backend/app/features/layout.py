"""Posições e medidas de pixel usadas só pelo diagnóstico da thumbnail (não entram no modelo)."""

import cv2
import numpy as np


def text_contrast(gray: np.ndarray, box: list[float]) -> float:
    """Diferença de luz (0 a 1) entre os tons claros e escuros dentro da caixa do texto."""
    height, width = gray.shape
    x1, x2 = int(box[0] * width), max(int(box[2] * width), int(box[0] * width) + 1)
    y1, y2 = int(box[1] * height), max(int(box[3] * height), int(box[1] * height) + 1)
    crop = gray[y1:y2, x1:x2]
    threshold, _ = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    light, dark = crop[crop > threshold], crop[crop <= threshold]
    if not light.size or not dark.size:
        return 0.0
    return float((light.mean() - dark.mean()) / 255)


def measure(rgb: np.ndarray, blocks: list[dict], faces: list[list[float]]) -> dict:
    height, width = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    reduced = cv2.resize(gray, (640, max(1, round(640 * height / width))), interpolation=cv2.INTER_AREA)
    return {
        "width": width,
        "height": height,
        "sharpness": float(cv2.Laplacian(reduced, cv2.CV_64F).var()),
        "shadows": float((reduced < 30).mean()),
        "highlights": float((reduced > 235).mean()),
        "text": [block | {"contrast": text_contrast(gray, block["box"])} for block in blocks],
        "faces": faces,
    }
