"""Comandos de terminal (agendados por cron)."""

import json
import logging
from pathlib import Path

import typer
from alembic.config import Config

from alembic import command
from app.collector import commands
from app.collector.youtube import YouTubeClient
from app.config import BACKEND_DIR, get_settings
from app.gate import analysis_schema, derived_enabled
from app.jobs import run_job

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
app = typer.Typer(no_args_is_help=True)


def job(name, work):
    if not run_job(name, work):
        raise typer.Exit(1)


@app.command()
def migrate():
    """Cria ou atualiza as tabelas."""
    command.upgrade(Config(BACKEND_DIR / "alembic.ini"), "head")


@app.command()
def synth(channels: int = 200, per_channel: int = 50):
    """Gera a base sintética (apaga a anterior)."""
    from app.synthetic.generator import generate

    job("synth", lambda: f"{generate(channels, per_channel)} vídeos sintéticos")


@app.command("add-channels")
def add_channels(file: Path):
    """Arquivo com uma linha por canal: ID ou @handle, e opcionalmente ,nicho."""
    entries = []
    for line in file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            ref, _, niche = line.partition(",")
            entries.append((ref.strip(), niche.strip() or None))
    job("add-channels", lambda: f"{commands.add_channels(YouTubeClient(), entries)} canais")


@app.command("discover-channels")
def discover_channels(query: str, niche: str):
    job("discover-channels",
        lambda: f"{commands.discover_channels(YouTubeClient(), query, niche)} canais novos")


@app.command("sync-videos")
def sync_videos(per_channel: int = 60):
    job("sync-videos", lambda: f"{commands.sync_videos(YouTubeClient(), per_channel)} vídeos")


@app.command("snapshot-stats")
def snapshot_stats():
    job("snapshot-stats", lambda: f"{commands.snapshot_stats(YouTubeClient())} registros")


@app.command("refresh-or-delete")
def refresh_or_delete():
    def work():
        try:
            renewed, removed = commands.refresh_or_delete(YouTubeClient())
            return f"{renewed} renovados, {removed} removidos"
        finally:
            commands.purge_expired()  # vencidos saem mesmo se a renovação falhar

    job("refresh-or-delete", work)


@app.command("track-evaluations")
def track_evaluations():
    job("track-evaluations", lambda: f"{commands.track_evaluations(YouTubeClient())} medições")


@app.command()
def extract(limit: int = 1000, shard: int = 0, shards: int = 1):
    from app.features.pipeline import extract_pending

    job("extract", lambda: f"{extract_pending(analysis_schema(), limit, shard=shard, shards=shards)} thumbnails")


@app.command("compute-metrics")
def compute_metrics():
    from app.metrics.multiplier import compute_all

    job("compute-metrics", lambda: f"{compute_all(analysis_schema())} vídeos")


@app.command()
def patterns():
    from app.patterns.discover import run

    job("patterns", lambda: f"{run(analysis_schema())} padrões")


@app.command()
def train():
    """Treina; só publica o modelo que passar nos mínimos."""
    from app.model.train import train as train_model

    def work():
        report = train_model(analysis_schema())
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return f"aprovado={report['approved']} publicado={report['promoted']}"

    job("train", work)


@app.command("eval-extractor")
def eval_extractor():
    """Compara o extrator com o gabarito humano."""
    from app.features import extractor, golden

    predictions = {
        name: extractor.extract_thumbnail((golden.golden_dir() / name).read_bytes())[0]
        for name in golden.read_labels()
    }
    for attribute, result in golden.compare(golden.read_labels(), predictions).items():
        accuracy = "sem dados" if result["accuracy"] is None else f"{result['accuracy']:.0%}"
        status = "ok" if result["approved"] else "ABAIXO"
        print(f"{attribute:22} {accuracy:>9} (mín. {result['minimum']:.0%}, n={result['n']}) {status}")


@app.command()
def warmup():
    """Baixa os modelos de visão (cerca de 1,5 GB) e testa o extrator. Rode uma vez após instalar."""
    import io

    from PIL import Image

    from app.features import extractor, siglip

    def work():
        buffer = io.BytesIO()
        Image.new("RGB", (1280, 720), "navy").save(buffer, "PNG")
        extractor.extract_thumbnail(buffer.getvalue())
        siglip.embed_text("teste")
        return "modelos prontos"

    job("warmup", work)


@app.command()
def daily():
    """Rotina diária. Um passo que falha não impede os demais."""
    failed = False
    steps = [refresh_or_delete, snapshot_stats, sync_videos, track_evaluations]
    if not get_settings().youtube_api_key.get_secret_value():
        commands.purge_expired()
        steps = []
        typer.echo("Sem YOUTUBE_API_KEY: só a limpeza de dados vencidos foi feita.")
    if derived_enabled():
        steps += [extract, compute_metrics, patterns]
    for step in steps:
        try:
            step() if step not in (sync_videos, extract) else step(60 if step is sync_videos else 1000)
        except typer.Exit:
            failed = True
    if failed:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
