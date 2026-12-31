"""Frases-modelo e mudanças simuladas. Sem IA generativa."""

from app.features.schema import style_labels

LABELS = {
    "title_len": ("tamanho do título", "{:.0f} caracteres"),
    "title_words": ("palavras no título", "{:.0f}"),
    "title_has_number": ("número no título", "bool"),
    "title_is_question": ("pergunta no título", "bool"),
    "title_is_list": ("título em lista", "bool"),
    "title_caps_ratio": ("letras maiúsculas no título", "{:.0%}"),
    "title_urgency": ("urgência no título", "bool"),
    "title_curiosity": ("curiosidade no título", "bool"),
    "hashtag_count": ("hashtags", "{:.0f}"),
    "hashtag_generic_count": ("hashtags genéricas", "{:.0f}"),
    "hashtag_in_title": ("hashtag no título", "bool"),
    "brightness": ("brilho", "{:.0%}"),
    "contrast": ("contraste", "{:.0%}"),
    "saturation": ("saturação", "{:.0%}"),
    "colorfulness": ("variedade de cores", "{:.0%}"),
    "edge_density": ("densidade visual", "{:.0%}"),
    "face_count": ("rostos", "{:.0f}"),
    "face_area": ("tamanho do rosto", "{:.0%} da imagem"),
    "face_x": ("posição horizontal do rosto", "{:.0%}"),
    "face_y": ("posição vertical do rosto", "{:.0%}"),
    "mouth_open": ("boca aberta", "{:.0%}"),
    "smile": ("sorriso", "{:.0%}"),
    "text_words": ("palavras na imagem", "{:.0f}"),
    "text_blocks": ("blocos de texto", "{:.0f}"),
    "text_area": ("área com texto", "{:.0%}"),
    "text_y": ("posição do texto", "{:.0%} da altura"),
    "text_title_overlap": ("repetição do título na imagem", "{:.0%}"),
}

# Só título: os pontos da imagem saem de diagnose.py.
# (frase, quando se aplica, mudança)
SUGGESTIONS = [
    ("Coloque um número no título", lambda r: not r["title_has_number"], {"title_has_number": 1}),
    ("Transforme o título em pergunta", lambda r: not r["title_is_question"], {"title_is_question": 1}),
]


def describe(key: str, value: float) -> tuple[str, str]:
    if key.startswith("style_"):
        return style_labels()[key[6:]]["name"], "sim" if value else "não"
    name, fmt = LABELS[key]
    return name, ("sim" if value else "não") if fmt == "bool" else fmt.format(value)
