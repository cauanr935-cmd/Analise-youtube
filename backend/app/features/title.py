"""Atributos do título e das hashtags: regras e dicionários editáveis."""

import re
import unicodedata
from functools import lru_cache

import yaml

from app.collector.parse import hashtags as find_hashtags
from app.config import get_settings


@lru_cache
def dictionaries() -> dict:
    return yaml.safe_load((get_settings().config_dir / "title_dictionaries.yaml").read_text())


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def words(text: str) -> list[str]:
    return re.findall(r"\w+", normalize(text))


def content_words(text: str) -> set[str]:
    stop = {normalize(w) for w in dictionaries()["stopwords"]}
    return {w for w in words(text) if w not in stop}


def _contains_any(text: str, terms: list[str]) -> bool:
    haystack = f" {' '.join(words(text))} "
    return any(f" {' '.join(words(term))} " in haystack for term in terms)


def title_features(title: str, tags: list[str] | None = None) -> dict:
    d = dictionaries()
    in_title = find_hashtags(title)
    all_tags = list(dict.fromkeys([t.lstrip("#").lower() for t in (tags or [])] + in_title))
    clean = re.sub(r"#\w+", "", title).strip()
    letters = [c for c in clean if c.isalpha()]
    nouns = "|".join(normalize(n) for n in d["list_nouns"])
    generic = {normalize(g) for g in d["generic_hashtags"]}
    return {
        "title_len": len(clean),
        "title_words": len(words(clean)),
        "title_has_number": int(bool(re.search(r"\d", clean))),
        "title_is_question": int("?" in clean),
        "title_is_list": int(bool(re.search(rf"\b\d+\s+(?:\w+\s+)?(?:{nouns})\b", normalize(clean)))),
        "title_caps_ratio": sum(c.isupper() for c in letters) / len(letters) if letters else 0.0,
        "title_urgency": int(_contains_any(clean, d["urgency"])),
        "title_curiosity": int(_contains_any(clean, d["curiosity"])),
        "hashtag_count": len(all_tags),
        "hashtag_generic_count": sum(normalize(t) in generic for t in all_tags),
        "hashtag_in_title": int(bool(in_title)),
    }


def text_title_overlap(image_text: str, title: str) -> float:
    """Fração das palavras da imagem que já estão no título (1 = só repete)."""
    image = content_words(image_text)
    return len(image & content_words(title)) / len(image) if image else 0.0
