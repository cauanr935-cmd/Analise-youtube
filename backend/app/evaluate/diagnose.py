"""Diagnóstico da thumbnail enviada: regras de design sobre a própria imagem.

Não usa dados de outros canais nem o modelo. São boas práticas, não promessa de mais views.
"""

FIX, TRY, OK = "melhorar", "testar", "ok"
TIMESTAMP = (0.80, 0.82, 1.0, 1.0)  # canto onde o YouTube escreve a duração


def _share(inner: list[float], outer: list[float] | tuple) -> float:
    """Fração da caixa `outer` coberta por `inner`."""
    w = min(inner[2], outer[2]) - max(inner[0], outer[0])
    h = min(inner[3], outer[3]) - max(inner[1], outer[1])
    area = (outer[2] - outer[0]) * (outer[3] - outer[1])
    return max(w, 0) * max(h, 0) / area if area else 0.0


def _quoted(blocks: list[dict]) -> str:
    return ", ".join(f"“{b['text']}”" for b in blocks)


def diagnose(features: dict, layout: dict, repeated: list[int] | None = None) -> list[dict]:
    """`repeated` são os números dos títulos que quase só repetem o texto da imagem."""
    items: list[dict] = []

    def add(area: str, status: str, name: str, found: str, how: str = "") -> None:
        items.append({"area": area, "status": status, "name": name, "found": found,
                      "how": "" if status == OK else how})

    blocks, faces = layout["text"], layout["faces"]
    words = int(features["text_words"])

    if not blocks:
        add("Texto", TRY, "Texto na imagem", "Nenhum texto foi lido.",
            "Teste uma versão com 2 ou 3 palavras grandes que completem o título. "
            "Se a imagem já tem texto, ele pode estar pequeno ou apagado demais para ler.")
    else:
        add("Texto", FIX if words > 5 else TRY if words > 3 else OK, "Quantidade de palavras",
            f"{words} palavra(s) lida(s).",
            "Corte para até 3 palavras. Deixe na imagem só a ideia que dá vontade de clicar.")
        tallest = max(b["box"][3] - b["box"][1] for b in blocks)
        add("Texto", FIX if tallest < 0.10 else TRY if tallest < 0.15 else OK, "Tamanho da letra no celular",
            f"A maior linha ocupa {tallest:.0%} da altura.",
            "Aumente a letra principal para pelo menos 15% da altura (cerca de 110 px em 1280×720).")
        weak = [b for b in blocks if b["contrast"] < 0.35]
        add("Texto", FIX if weak else OK, "Destaque do texto contra o fundo",
            f"Pouca diferença de luz em {_quoted(weak)}." if weak else "O texto se separa bem do fundo.",
            "Use letra clara sobre área escura (ou o contrário), com contorno, sombra ou uma faixa atrás.")
        add("Texto", FIX if len(blocks) > 3 else OK, "Blocos de texto", f"{len(blocks)} bloco(s) separado(s).",
            "Junte em 1 ou 2 blocos, para o olho ter uma ordem de leitura.")
        hidden = [b for b in blocks if _share(b["box"], TIMESTAMP) > 0.08]
        add("Texto", FIX if hidden else OK, "Canto da duração do vídeo",
            f"{_quoted(hidden)} fica onde o YouTube mostra a duração." if hidden
            else "Nenhum texto no canto inferior direito.",
            "Suba o texto ou leve para a esquerda: a etiqueta de duração cobre esse canto.")
        tight = [b for b in blocks if min(b["box"][0], b["box"][1], 1 - b["box"][2], 1 - b["box"][3]) < 0.02]
        add("Texto", TRY if tight else OK, "Margem das bordas",
            f"{_quoted(tight)} encosta na borda." if tight else "O texto tem respiro nas bordas.",
            "Deixe uma margem de uns 5% em toda a volta.")
        covered = any(_share(b["box"], face) > 0.15 for b in blocks for face in faces)
        if faces:
            add("Texto", FIX if covered else OK, "Texto sobre o rosto",
                "O texto cobre parte de um rosto." if covered else "O texto não cobre rostos.",
                "Mova o texto para o lado oposto ao rosto.")
    if repeated:
        add("Texto", TRY, "Repetição do título",
            "A imagem repete o que já está no título " + ", ".join(str(n) for n in repeated) + ".",
            "Use na imagem uma informação nova: o resultado, a reação, o número ou o conflito.")

    if not faces:
        add("Rosto", TRY, "Presença de rosto", "Nenhum rosto foi encontrado.",
            "Teste uma versão com o seu rosto em destaque. Rostos muito pequenos podem não ser detectados.")
    else:
        add("Rosto", TRY if len(faces) > 2 else OK, "Número de rostos", f"{len(faces)} rosto(s).",
            "Com muita gente, ninguém vira o foco. Teste com uma ou duas pessoas em destaque.")
        main = max(faces, key=lambda f: (f[2] - f[0]) * (f[3] - f[1]))
        area = (main[2] - main[0]) * (main[3] - main[1])
        add("Rosto", FIX if area < 0.05 else TRY if area < 0.10 else OK, "Tamanho do rosto principal",
            f"Ocupa {area:.0%} da imagem.",
            "Aproxime ou recorte para o rosto ocupar de 10% a 30% da imagem.")
        cut = min(main[0], main[1], 1 - main[2], 1 - main[3]) < 0.005
        add("Rosto", TRY if cut else OK, "Enquadramento do rosto",
            "O rosto encosta na borda." if cut else "O rosto está inteiro dentro da imagem.",
            "Recue ou reposicione para não cortar o rosto.")
        flat = features["mouth_open"] < 0.10 and features["smile"] < 0.25
        add("Rosto", TRY if flat else OK, "Expressão",
            "Expressão neutra." if flat else "A expressão é visível (sorriso ou boca aberta).",
            "Teste uma foto com emoção clara e ligada ao assunto: surpresa, alegria ou preocupação.")

    clutter = features["edge_density"]
    add("Composição", FIX if clutter > 0.18 else TRY if clutter > 0.12 else OK, "Poluição visual",
        "Muitos detalhes disputando atenção." if clutter > 0.12 else "Poucos elementos disputando atenção.",
        "Desfoque ou escureça o fundo e remova objetos, ícones e setas que não contam a história.")

    light = features["brightness"]
    if light < 0.30 or layout["shadows"] > 0.45:
        add("Luz e cor", FIX, "Iluminação", "A imagem está escura.",
            "Clareie principalmente o rosto e o assunto. Telas com brilho baixo escondem os detalhes.")
    elif light > 0.75 or layout["highlights"] > 0.35:
        add("Luz e cor", TRY, "Iluminação", "Há muita área clara, quase branca.",
            "Reduza as altas luzes: o branco se mistura com o fundo claro do YouTube.")
    else:
        add("Luz e cor", OK, "Iluminação", "Nem escura nem estourada.")
    add("Luz e cor", FIX if features["contrast"] < 0.18 else OK, "Separação entre claro e escuro",
        "A imagem está lavada." if features["contrast"] < 0.18 else "Há boa variação de tons.",
        "Separe o assunto do fundo: fundo mais escuro e sujeito mais claro, ou o contrário.")
    dull = features["saturation"] < 0.22 and features["colorfulness"] < 0.15
    add("Luz e cor", TRY if dull else OK, "Cores", "Cores apagadas." if dull else "As cores têm presença.",
        "Escolha uma cor forte de destaque para o texto ou para o fundo.")

    width, height = layout["width"], layout["height"]
    add("Arquivo", FIX if width < 1280 else OK, "Resolução", f"{width}×{height}.",
        "Exporte em 1280×720 ou maior.")
    add("Arquivo", FIX if abs(width / height - 16 / 9) > 0.03 else OK, "Proporção",
        "16:9." if abs(width / height - 16 / 9) <= 0.03 else "Não é 16:9.",
        "Use 16:9, senão o YouTube corta ou põe faixas.")
    blurry = layout["sharpness"] < 50
    add("Arquivo", TRY if blurry else OK, "Nitidez",
        "A imagem parece borrada." if blurry else "A imagem está nítida.",
        "Use a foto original em foco, sem ampliar um recorte pequeno.")

    order = {FIX: 0, TRY: 1, OK: 2}
    return sorted(items, key=lambda i: order[i["status"]])
