from sqlalchemy import select

from app import jobs
from app.db import session_scope
from app.models import JobRun


def test_failure_is_recorded_and_alerts(monkeypatch, clean_real):
    sent = []
    monkeypatch.setattr(jobs, "alert", sent.append)

    def broken():
        raise RuntimeError("falha proposital")

    assert not jobs.run_job("teste", broken)
    assert jobs.run_job("teste", lambda: "certo")
    assert len(sent) == 1 and "falha proposital" in sent[0]
    with session_scope("public") as db:
        assert [r.ok for r in db.scalars(select(JobRun).order_by(JobRun.id))] == [False, True]
