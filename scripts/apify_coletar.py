"""Busca vídeos pelo Apify só em canais que a coleta oficial não tem.

Grava em data/apify/, separado do banco da API. Trava de gasto: --teto (US$), por execução;
o plano Free corta em US$ 5 no mês. O token é lido do .env e nunca é impresso.
"""

import argparse
import csv
import json
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.apify.com/v2"
PRECO = 0.004  # US$ por vídeo no plano Free
BUSCAS = {
    "diário de um founder": "startups e build in public",
    "abrindo uma startup": "startups e build in public",
    "vlog universitário": "vida universitária e vlogs",
    "morando sozinho faculdade": "vida universitária e vlogs",
}


def apify(path, body=None):
    env = dict(l.split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l)
    request = urllib.request.Request(
        f"{API}/{path}",
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {env['APIFY_TOKEN'].strip()}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=330) as response:
        return json.load(response)


def canais_da_api():
    sql = "select id from channels"
    out = subprocess.run(
        ["docker", "compose", "exec", "-T", "db", "psql", "-U", "yt", "-d", "yt", "-tAc", sql],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    return set(out.stdout.split())


def segundos(duracao):
    total = 0
    for parte in (duracao or "0").split(":"):
        total = total * 60 + int(parte)
    return total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--teto", type=float, default=0.5)
    parser.add_argument("--run", help="ID de uma execução anterior")
    args = parser.parse_args()

    dados = apify("users/me/limits")["data"]
    resta = 5 - dados["current"]["monthlyUsageUsd"]
    teto = min(args.teto, resta)
    por_busca = int(teto / PRECO / len(BUSCAS))
    if por_busca < 1 and not args.run:
        raise SystemExit(f"Sem crédito: restam US$ {resta:.2f}")

    if args.run:  # recupera uma execução já paga
        run = apify(f"actor-runs/{args.run}")["data"]
    else:
        run = apify(
            f"acts/streamers~youtube-scraper/runs?maxTotalChargeUsd={teto:.2f}",
            {"searchQueries": list(BUSCAS), "maxResults": por_busca,
             "maxResultsShorts": 0, "maxResultStreams": 0},
        )["data"]
    while run["status"] in ("READY", "RUNNING"):
        time.sleep(5)
        run = apify(f"actor-runs/{run['id']}?waitForFinish=60")["data"]
    print("execução", run["id"], run["status"])
    itens = apify(f"datasets/{run['defaultDatasetId']}/items")
    pasta = ROOT / "data" / "apify"
    pasta.mkdir(parents=True, exist_ok=True)
    agora = f"{datetime.now():%Y%m%d-%H%M%S}"
    (pasta / f"bruto-{agora}.json").write_text(json.dumps(itens, ensure_ascii=False))

    arquivo = pasta / "videos.csv"
    vistos = set()
    if arquivo.exists():
        with arquivo.open() as f:
            vistos = {linha["video_id"] for linha in csv.DictReader(f)}
    canais = canais_da_api()  # lido depois da busca, para pegar o que entrou nesse meio tempo

    novos, repetidos, curtos = [], 0, 0
    for item in itens:
        if not item.get("id") or item.get("channelId") in canais or item["id"] in vistos:
            repetidos += 1
        elif segundos(item.get("duration")) <= 180:
            curtos += 1
        else:
            vistos.add(item["id"])
            busca = item.get("input") or item.get("searchQuery") or ""
            novos.append({
                "video_id": item["id"], "canal_id": item.get("channelId"),
                "canal": item.get("channelName"), "inscritos": item.get("numberOfSubscribers"),
                "nicho": BUSCAS.get(busca, ""), "busca": busca, "titulo": item.get("title"),
                "thumbnail_url": item.get("thumbnailUrl"), "visualizacoes": item.get("viewCount"),
                "curtidas": item.get("likes"), "comentarios": item.get("commentsCount"),
                "publicado_em": item.get("date"), "coletado_em": agora,
            })
    if novos:
        escrever_cabecalho = not arquivo.exists()
        with arquivo.open("a", newline="") as f:
            saida = csv.DictWriter(f, fieldnames=list(novos[0]))
            if escrever_cabecalho:
                saida.writeheader()
            saida.writerows(novos)

    uso = apify("users/me/limits")["data"]["current"]["monthlyUsageUsd"]
    print(f"recebidos={len(itens)} novos={len(novos)} repetidos={repetidos} curtos={curtos} "
          f"canais_novos={len({n['canal_id'] for n in novos})} uso_no_mes=US${uso:.3f}")
    for campo in ("titulo", "thumbnail_url", "visualizacoes", "curtidas", "comentarios", "nicho"):
        print(f"  sem {campo}: {sum(n[campo] in (None, '') for n in novos)}")


if __name__ == "__main__":
    main()
