"""Rostos com MediaPipe Face Landmarker. Só geometria e expressão: ninguém é identificado."""

from functools import lru_cache

import numpy as np

from app.features.models_download import face_model_path


@lru_cache
def _landmarker():
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    options = vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(face_model_path())),
        output_face_blendshapes=True,
        num_faces=5,
    )
    return mp, vision.FaceLandmarker.create_from_options(options)


def _windows(width: int, height: int):
    """Imagem inteira e recortes sobrepostos. O detector do MediaPipe foi feito para rostos
    próximos (selfie) e perde os médios e pequenos de uma thumbnail."""
    yield 0, 0, width, height
    for share, columns, rows in ((0.6, 3, 2), (0.4, 4, 3)):
        w = int(width * share)
        h = min(int(w * 0.85), height)
        for row in range(rows):
            for column in range(columns):
                x = round((width - w) * column / (columns - 1))
                y = round((height - h) * row / (rows - 1))
                yield x, y, x + w, y + h


def overlap(a: tuple, b: tuple) -> float:
    """Interseção sobre a menor caixa: junta o mesmo rosto visto em recortes diferentes."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return w * h / smaller if smaller else 0.0


def face_features(rgb: np.ndarray) -> tuple[dict, list[list[float]]]:
    mp, landmarker = _landmarker()
    height, width = rgb.shape[:2]
    faces: list[dict] = []
    for x1, y1, x2, y2 in _windows(width, height):
        crop = np.ascontiguousarray(rgb[y1:y2, x1:x2])
        result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=crop))
        for i, landmarks in enumerate(result.face_landmarks):
            xs = (x1 + np.clip([p.x for p in landmarks], 0, 1) * (x2 - x1)) / width
            ys = (y1 + np.clip([p.y for p in landmarks], 0, 1) * (y2 - y1)) / height
            box = (float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max()))
            if any(overlap(box, f["box"]) > 0.4 for f in faces):
                continue
            shapes = {c.category_name: c.score for c in result.face_blendshapes[i]}
            faces.append(
                {
                    "box": box,
                    "area": (box[2] - box[0]) * (box[3] - box[1]),
                    "x": (box[0] + box[2]) / 2,
                    "y": (box[1] + box[3]) / 2,
                    "mouth_open": float(shapes.get("jawOpen", 0)),
                    "smile": float((shapes.get("mouthSmileLeft", 0) + shapes.get("mouthSmileRight", 0)) / 2),
                }
            )
    main = max(faces, key=lambda f: f["area"], default=None)
    features = {
        "face_count": len(faces),
        "face_area": main["area"] if main else 0.0,
        "face_x": main["x"] if main else 0.5,
        "face_y": main["y"] if main else 0.5,
        "mouth_open": main["mouth_open"] if main else 0.0,
        "smile": main["smile"] if main else 0.0,
    }
    return features, [list(f["box"]) for f in faces]
