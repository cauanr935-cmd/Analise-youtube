from pathlib import Path

import httpx

from app.config import get_settings

FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/"
    "face_landmarker.task"
)


def face_model_path() -> Path:
    path = get_settings().models_dir / "vendor" / "face_landmarker.task"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        response = httpx.get(FACE_MODEL_URL, timeout=120, follow_redirects=True)
        response.raise_for_status()
        partial = path.with_suffix(".part")
        partial.write_bytes(response.content)
        partial.rename(path)
    return path
