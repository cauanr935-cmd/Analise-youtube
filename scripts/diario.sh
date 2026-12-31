#!/bin/sh
# Rotina diária: coleta, renovação/exclusão, leitura das thumbnails novas e métricas.
# No dia 1 também retreina; o modelo só é publicado se passar nos mínimos.
cd "$(dirname "$0")/.." || exit 1
mkdir -p data
run() { /usr/bin/docker compose run --rm -T -e HF_HUB_OFFLINE=1 backend python -m app.cli "$@"; }
{
  echo "=== $(date '+%F %T')"
  run daily
  status=$?
  [ "$(date +%d)" = "01" ] && run train
  echo "=== fim $(date '+%F %T') status=$status"
  exit $status
} >>data/diario.log 2>&1
