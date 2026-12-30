from functools import lru_cache

import numpy as np

MIN_SCORE = 0.6


@lru_cache
def _ocr():
    from paddleocr import PaddleOCR

    return PaddleOCR(
        lang="pt",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        enable_mkldnn=False,
    )


def ocr_features(rgb: np.ndarray) -> tuple[dict, str]:
    height, width = rgb.shape[:2]
    result = _ocr().predict(rgb[:, :, ::-1].copy())[0]  # PaddleOCR espera BGR
    texts, boxes = [], []
    for text, score, box in zip(result["rec_texts"], result["rec_scores"], result["rec_boxes"], strict=True):
        if score >= MIN_SCORE and text.strip():
            texts.append(text.strip())
            boxes.append([float(v) for v in box])
    areas = [(x2 - x1) * (y2 - y1) / (width * height) for x1, y1, x2, y2 in boxes]
    total = sum(areas)
    y = sum(a * (b[1] + b[3]) / 2 / height for a, b in zip(areas, boxes, strict=True)) / total if total else 0.5
    features = {
        "text_words": sum(len(t.split()) for t in texts),
        "text_blocks": len(texts),
        "text_area": float(min(total, 1.0)),
        "text_y": float(y),
    }
    return features, " ".join(texts)
