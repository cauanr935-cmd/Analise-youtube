"""Lista única de atributos usados pelo extrator, pelo gerador sintético e pelo modelo."""

from functools import lru_cache

import yaml

from app.config import get_settings


@lru_cache
def style_labels() -> dict:
    return yaml.safe_load((get_settings().config_dir / "style_labels.yaml").read_text())["labels"]


TITLE_KEYS = [
    "title_len", "title_words", "title_has_number", "title_is_question", "title_is_list",
    "title_caps_ratio", "title_urgency", "title_curiosity",
    "hashtag_count", "hashtag_generic_count", "hashtag_in_title",
]
THUMB_BASE_KEYS = [
    "brightness", "contrast", "saturation", "colorfulness", "edge_density",
    "face_count", "face_area", "face_x", "face_y", "mouth_open", "smile",
    "text_words", "text_blocks", "text_area", "text_y",
]
COMBO_KEYS = ["text_title_overlap"]
CONTEXT_KEYS = ["subscribers_log", "duration_s", "category", "weekday", "hour", "niche", "language"]


def thumb_keys() -> list[str]:
    return THUMB_BASE_KEYS + [f"style_{key}" for key in style_labels()]


VARIANTS = ("context", "title", "full")


def model_keys(variant: str) -> list[str]:
    keys = list(CONTEXT_KEYS)
    if variant in ("title", "full"):
        keys += TITLE_KEYS
    if variant == "full":
        keys += thumb_keys() + COMBO_KEYS
    return keys
