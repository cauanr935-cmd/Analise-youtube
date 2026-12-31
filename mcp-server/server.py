"""MCP local (stdio): deixa o Claude consultar a plataforma que roda em localhost.

Só repassa chamadas para a API; toda análise (e a trava de `app/gate.py`) continua no backend.
"""

import mimetypes
import os
from pathlib import Path

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

BASE = os.environ.get("ANALISE_URL", "http://localhost:3000") + "/api"
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}

mcp = MCPServer(
    "analise-youtube",
    instructions=(
        "Avalia thumbnails e títulos (português; nichos de startups/build in public e vida universitária). "
        "O ranking acerta cerca de 6 em cada 10 ao comparar vídeos diferentes do mesmo canal; entre variações "
        "do mesmo vídeo não foi medido. Apresente como aposta, nunca como garantia. Use para descartar opções "
        "fracas e sugira testar as finalistas com o 'Testar e comparar' do YouTube Studio; não gere muitas "
        "versões só para subir no ranking. O modelo não conhece o conteúdo do vídeo."
    ),
)


def password() -> str:
    for line in ENV_FILE.read_text().splitlines():
        key, _, value = line.partition("=")
        if key.strip() == "APP_PASSWORD":
            return value.strip().strip("\"'")
    raise ToolError("APP_PASSWORD não está no .env")


def call(method: str, path: str, **kwargs) -> dict | list:
    try:
        with httpx.Client(base_url=BASE, timeout=600) as api:
            login = api.post("/login", json={"password": password()})
            login.raise_for_status()
            cookie = "; ".join(f"{k}={v}" for k, v in login.cookies.items())
            response = api.request(method, path, headers={"Cookie": cookie}, **kwargs)
    except httpx.TransportError as error:
        raise ToolError("Plataforma fora do ar. Rode `docker compose up -d` na pasta do projeto.") from error
    if response.is_error:
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = response.text[:200]
        raise ToolError(f"Erro {response.status_code}: {detail}")
    return response.json()


def upload(path: str) -> tuple:
    file = Path(path).expanduser()
    if file.suffix.lower() not in IMAGE_SUFFIXES or not file.is_file():
        raise ToolError(f"Não é um arquivo JPEG, PNG ou WebP: {path}")
    return ("thumbnails", (file.name, file.read_bytes(), mimetypes.guess_type(file.name)[0] or "image/jpeg"))


def evaluate(thumbnails: list[str], titles: list[str], hashtags: list[str], canal_id: str,
             views_tipicas: float | None, duracao_min: float) -> dict:
    if not 1 <= len(thumbnails) <= 10 or not 1 <= len(titles) <= 3:
        raise ToolError("Envie de 1 a 10 thumbnails e de 1 a 3 títulos.")
    data = {"titles": titles, "hashtags": " ".join(hashtags), "channel_id": canal_id,
            "duration_s": str(round(duracao_min * 60))}
    if views_tipicas:
        data["typical_views"] = str(views_tipicas)
    return call("POST", "/evaluations", files=[upload(p) for p in thumbnails], data=data)


@mcp.tool()
def comparar_opcoes(thumbnails: list[str], titulos: list[str], duracao_min: float = 10,
                    hashtags: list[str] | None = None, canal_id: str = "",
                    views_tipicas: float | None = None) -> dict:
    """Ordena de 1 a 10 thumbnails e de 1 a 3 títulos, da melhor aposta para a pior, e aponta o que
    rever em cada imagem. thumbnails: caminhos de arquivos locais (JPEG, PNG ou WebP, mínimo 640x360,
    até 5 MB). duracao_min: duração do vídeo, acima de 3. Cada combinação volta com vezes_o_tipico
    (1.0 = vídeo típico do canal) e, se informar canal_id ou views_tipicas (1º mês), com views em 30,
    90 e 365 dias. A primeira chamada pode levar mais de um minuto."""
    result = evaluate(thumbnails, titulos, hashtags or [], canal_id, views_tipicas, duracao_min)
    ranking = result.get("ranking")
    return {
        "ranking": [
            {"posicao": n, "thumbnail": thumbnails[o["thumbnail"]], "titulo": titulos[o["title"]],
             "vezes_o_tipico": round(o["factor"], 2), "views": o["views"]}
            for n, o in enumerate(ranking["order"], 1)
        ] if ranking else None,
        "acerto_do_modelo": ranking["accuracy"] if ranking else None,
        "pontos_a_rever": [
            {"thumbnail": thumbnails[d["thumbnail"]], "itens": [i for i in d["items"] if i["status"] != "ok"]}
            for d in result["diagnostics"]
        ],
        "aviso": result["notice"],
    }


@mcp.tool()
def diagnosticar_thumbnail(thumbnail: str, titulo: str) -> dict:
    """Aplica regras de design a uma thumbnail (caminho local) e diz o que rever. O título serve para
    ver se o texto da imagem só repete o título. São boas práticas, não garantia de views."""
    result = evaluate([thumbnail], [titulo], [], "", None, 10)
    return {"itens": result["diagnostics"][0]["items"] if result["diagnostics"] else []}


@mcp.tool()
def padroes_do_nicho(nicho: str = "") -> dict:
    """Padrões de thumbnail e título e outros fatores (assunto, duração). median_multiplier abaixo de 1
    significa que o padrão rende MENOS que o normal do canal (evite), acima de 1 rende mais.
    São associações, não causa. Cada padrão traz o recorte em que foi achado
    (nicho ou faixa de inscritos). Há poucos; não invente padrões além dos devolvidos."""
    bands = ["", "até 10 mil", "10 a 100 mil", "100 mil a 1 milhão", "acima de 1 milhão"]
    patterns, niches = [], []
    for band in bands:  # a API guarda recortes por nicho OU por faixa de inscritos
        found = call("GET", "/patterns", params={"niche": "" if band else nicho, "size_band": band})
        niches = found["niches"]
        if band and nicho:
            continue
        for pattern in found["patterns"]:
            pattern["examples"] = [v["title"] for v in pattern["examples"]][:3]
            patterns.append(pattern)
    return {"nichos": niches, "padroes": patterns, "fatores": call("GET", "/factors")["factors"]}


@mcp.tool()
def listar_canais() -> list:
    """Canais da base (id, nome, nicho), para usar em estimar_views."""
    return call("GET", "/channels")


@mcp.tool()
def estimar_views(canal_id: str = "", views_tipicas: float | None = None) -> dict:
    """Views acumuladas em 1 mês, 3 meses e 1 ano. Informe um canal da base OU as views típicas do
    primeiro mês. Depende do canal, não da thumbnail nem do título."""
    if not canal_id and not views_tipicas:
        raise ToolError("Informe canal_id ou views_tipicas.")
    params = {"channel_id": canal_id} if canal_id else {"typical_views": views_tipicas}
    return call("GET", "/horizons", params=params)


if __name__ == "__main__":
    mcp.run("stdio")
