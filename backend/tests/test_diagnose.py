from app.evaluate.diagnose import diagnose

FEATURES = {"text_words": 2, "mouth_open": 0.4, "smile": 0.5, "edge_density": 0.05,
            "brightness": 0.5, "contrast": 0.3, "saturation": 0.6, "colorfulness": 0.3}
LAYOUT = {"width": 1280, "height": 720, "sharpness": 300, "shadows": 0.1, "highlights": 0.05,
          "faces": [[0.55, 0.15, 0.9, 0.75]],
          "text": [{"text": "DEU CERTO", "box": [0.08, 0.1, 0.45, 0.35], "contrast": 0.8}]}


def statuses(features, layout, repeated=None):
    return {i["name"]: i["status"] for i in diagnose(features, layout, repeated)}


def test_good_thumbnail_has_nothing_to_fix():
    assert set(statuses(FEATURES, LAYOUT).values()) == {"ok"}


def test_bad_thumbnail_lists_each_problem():
    features = FEATURES | {"text_words": 9, "brightness": 0.15, "contrast": 0.1, "edge_density": 0.25}
    layout = LAYOUT | {
        "width": 640, "height": 360, "faces": [[0.8, 0.8, 0.95, 0.95]],
        "text": [{"text": "miúdo", "box": [0.8, 0.9, 0.99, 0.95], "contrast": 0.1}],
    }
    found = statuses(features, layout, [1])
    for name in ("Quantidade de palavras", "Tamanho da letra no celular", "Destaque do texto contra o fundo",
                 "Canto da duração do vídeo", "Texto sobre o rosto", "Tamanho do rosto principal",
                 "Poluição visual", "Iluminação", "Separação entre claro e escuro", "Resolução"):
        assert found[name] == "melhorar", name
    assert found["Repetição do título"] == "testar"
    items = diagnose(features, layout)
    assert items[0]["status"] == "melhorar" and all(i["how"] for i in items if i["status"] != "ok")


def test_without_text_or_face():
    found = statuses(FEATURES | {"text_words": 0}, LAYOUT | {"text": [], "faces": []})
    assert found["Texto na imagem"] == found["Presença de rosto"] == "testar"
