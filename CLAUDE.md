# Regras do projeto (ver SPEC.md)

- Dados do YouTube só pela API oficial. Nada de scraping, yt-dlp ou bases raspadas.
- DERIVED_METRICS_ENABLED começa em false. Com false, nenhum código calcula, grava ou exibe atributo de thumbnail ou título, multiplicador, padrão entre canais ou previsão a partir de dados de canais de terceiros. Toda análise passa por `app/gate.py`.
- Nenhum serviço pago por uso. O Apify não faz parte da coleta; nunca crie conta, assine plano, cadastre cartão ou adicione crédito nele.
- Nenhuma API de IA generativa no produto (Claude, GPT, Gemini ou similar). Atributos e explicações saem de código, visão computacional aberta e regras.
- Segredos só em .env. Nunca imprimir, registrar em log ou commitar.
- Testes não chamam APIs reais; use dados gravados ou sintéticos.
- Shorts, retenção e conteúdo do vídeo estão fora do escopo.

## Comandos
- Testes: `cd backend && .venv/bin/pytest` (precisa do Postgres: `docker compose up -d db`)
- Lint: `cd backend && .venv/bin/ruff check .`
- Jobs: `cd backend && .venv/bin/python -m app.cli --help`
