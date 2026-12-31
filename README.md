# Análise de thumbnails e títulos do YouTube

Especificação em [SPEC.md](SPEC.md). Regras de desenvolvimento em [CLAUDE.md](CLAUDE.md).

## Subir

```bash
cp .env.example .env      # preencha
docker compose up -d --build
docker compose exec backend python -m app.cli warmup           # baixa ~1,5 GB de modelos, uma vez
docker compose exec backend python -m app.cli synth            # base sintética
docker compose exec backend python -m app.cli compute-metrics
docker compose exec backend python -m app.cli patterns
docker compose exec backend python -m app.cli train
```

Abra http://localhost:3000 e entre com a `APP_PASSWORD`.

## Coletar dados reais (precisa da `YOUTUBE_API_KEY`)

```bash
cp canais.exemplo.txt canais.txt   # preencha com os seus canais
docker compose cp canais.txt backend:/srv/data/canais.txt
docker compose exec backend python -m app.cli add-channels /srv/data/canais.txt
docker compose exec backend python -m app.cli sync-videos
docker compose exec backend python -m app.cli discover-channels "build in public" "startups e build in public"
```

Agendamento: um timer do systemd do usuário (`analise-youtube.timer`) roda
[scripts/diario.sh](scripts/diario.sh) às 20h, ou ao ligar o computador se perdeu o horário. Registro em
`data/diario.log`. Ver: `systemctl --user list-timers`. Desligar:
`systemctl --user disable --now analise-youtube.timer`. Sem systemd, use
[scripts/crontab.exemplo](scripts/crontab.exemplo). Falhas vão para a tela Coleta e, se
`ALERT_WEBHOOK_URL` estiver preenchida, para o webhook.

## A trava `DERIVED_METRICS_ENABLED`

Com `false` (padrão), atributos, multiplicador, padrões, treino e avaliação só usam o schema `synthetic`.
Os dados coletados ficam no schema `public` e aparecem crus no Explorador. Só mude para `true` depois do
aceite do adendo pelo YouTube; depois rode `extract`, `compute-metrics`, `patterns` e `train`.

## Desenvolvimento

```bash
cd backend && python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev,vision]'
docker run -d --rm --name yt-test-db -e POSTGRES_USER=yt -e POSTGRES_PASSWORD=yt -e POSTGRES_DB=yt_test \
  -p 127.0.0.1:5434:5432 pgvector/pgvector:pg16
.venv/bin/pytest && .venv/bin/ruff check .
cd ../frontend && npm ci && npm run dev
```

## Decisões que vão além da SPEC

- Padrões usam correção Benjamini-Hochberg com q < 0,01; com 0,05 passavam efeitos nulos na base sintética.
- "Boca aberta" é comparada só entre thumbnails com rosto, e "imagem repete o título" só entre as com texto.
- A chave da API vai no cabeçalho `X-goog-api-key`, para não aparecer em URLs de log.
- Métricas: a base inicial usa views acumuladas (limitação documentada em `app/metrics/multiplier.py`).

## Licenças (todas permitem uso comercial)

| Componente | Licença |
| --- | --- |
| OpenCV | Apache 2.0 |
| MediaPipe e modelo Face Landmarker | Apache 2.0 |
| PaddlePaddle, PaddleOCR e modelos PP-OCR | Apache 2.0 |
| SigLIP 2 (`google/siglip2-base-patch16-224`) | Apache 2.0 |
| PyTorch | BSD 3 cláusulas |
| Transformers | Apache 2.0 |
| LightGBM | MIT |
| pgvector | PostgreSQL License |
| psycopg | LGPL 3.0 (uso como biblioteca) |
| FastAPI, SQLAlchemy, Next.js, React | MIT |
