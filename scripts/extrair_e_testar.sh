#!/bin/sh
# Lê as thumbnails pendentes em 3 processos e depois roda o teste final do comparador.
for shard in 0 1 2; do
  python -c "from app.features.pipeline import extract_pending
print('parte $shard leu', extract_pending('public', 100000, shard=$shard, shards=3), flush=True)" &
done
wait
python -m app.model.pairwise
