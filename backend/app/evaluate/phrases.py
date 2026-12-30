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

# (frase, grupo, quando se aplica, mudança)
SUGGESTIONS = [
    ("Coloque um número no título", "title", lambda r: not r["title_has_number"], {"title_has_number": 1}),
    ("Transforme o título em pergunta", "title", lambda r: not r["title_is_question"], {"title_is_question": 1}),
    ("Use até 3 palavras na imagem", "thumb", lambda r: not 1 <= r["text_words"] <= 3,
     {"text_words": 3, "text_blocks": 1, "text_area": 0.09}),
    ("Aumente o contraste da imagem", "thumb", lambda r: r["contrast"] < 0.25, {"contrast": 0.3}),
    ("Destaque um único rosto grande", "thumb",
     lambda r: not (r["face_count"] == 1 and r["face_area"] >= 0.12), {"face_count": 1, "face_area": 0.2}),
    ("Use cores mais saturadas", "thumb", lambda r: r["saturation"] < 0.6, {"saturation": 0.7}),
]


def describe(key: str, value: float) -> tuple[str, str]:
    if key.startswith("style_"):
        return style_labels()[key[6:]]["name"], "sim" if value else "não"
    name, fmt = LABELS[key]
    return name, ("sim" if value else "não") if fmt == "bool" else fmt.format(value)
