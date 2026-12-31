# MCP local

Liga o Claude à plataforma em `localhost:3000` (ela precisa estar no ar: `docker compose up -d`).

```sh
python3 -m venv mcp-server/.venv
mcp-server/.venv/bin/pip install -r mcp-server/requirements.txt
claude mcp add -s user analise-youtube -- "$PWD/mcp-server/.venv/bin/python" "$PWD/mcp-server/server.py"
```

A senha é lida do `.env` (`APP_PASSWORD`). Ferramentas: `comparar_opcoes`, `diagnosticar_thumbnail`,
`padroes_do_nicho`, `listar_canais`, `estimar_views`.
