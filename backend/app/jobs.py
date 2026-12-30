"""Executa jobs registrando o resultado e avisando em caso de falha."""

import logging
from collections.abc import Callable

import httpx

from app.config import get_settings
from app.db import session_scope
from app.gate import REAL
from app.models import JobRun, utcnow

log = logging.getLogger("jobs")


def alert(message: str) -> None:
    url = get_settings().alert_webhook_url.get_secret_value()
    if not url:
        return
    try:
        httpx.post(url, json={"text": message}, timeout=10).raise_for_status()
    except httpx.HTTPError:
        log.error("Falha ao enviar o alerta.")  # sem a URL, que é segredo


def run_job(name: str, work: Callable[[], object]) -> bool:
    started = utcnow()
    try:
        ok, detail = True, str(work())
    except Exception as error:
        ok, detail = False, f"{type(error).__name__}: {error}"[:500]
        log.error("%s falhou: %s", name, detail)
        alert(f"Job {name} falhou: {detail}")
    with session_scope(REAL) as db:
        db.add(JobRun(job=name, started_at=started, ok=ok, detail=detail))
    return ok
