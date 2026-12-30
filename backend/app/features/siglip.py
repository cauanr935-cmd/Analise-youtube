"""SigLIP 2: rótulos de estilo e embeddings de imagem e texto."""

from functools import lru_cache

import numpy as np

from app.features.schema import style_labels

MODEL_ID = "google/siglip2-base-patch16-224"


@lru_cache
def _model():
    import torch
    from transformers import AutoModel, AutoProcessor

    return torch, AutoModel.from_pretrained(MODEL_ID).eval(), AutoProcessor.from_pretrained(MODEL_ID)


def _unit(vector) -> np.ndarray:
    array = vector.detach().cpu().numpy()
    return array / np.linalg.norm(array, axis=-1, keepdims=True)


def analyze_image(rgb: np.ndarray) -> tuple[dict, list[float]]:
    torch, model, processor = _model()
    labels = style_labels()
    inputs = processor(
        text=[label["prompt"].lower() for label in labels.values()],
        images=rgb,
        padding="max_length",
        max_length=64,
        return_tensors="pt",
    )
    with torch.no_grad():
        output = model(**inputs)
    probs = torch.sigmoid(output.logits_per_image)[0].tolist()
    features = {
        f"style_{key}": int(p >= label["threshold"])
        for (key, label), p in zip(labels.items(), probs, strict=True)
    }
    return features, _unit(output.image_embeds)[0].tolist()


def embed_text(text: str) -> list[float]:
    torch, model, processor = _model()
    inputs = processor(
        text=[text.lower()], padding="max_length", max_length=64, truncation=True, return_tensors="pt"
    )
    with torch.no_grad():
        output = model.get_text_features(**inputs)
    vector = getattr(output, "pooler_output", output)
    return _unit(vector)[0].tolist()
