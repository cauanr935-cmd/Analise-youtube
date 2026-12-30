"""Ponta a ponta na base sintética: métricas, padrões, modelo, avaliador e API."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select

from app.db import session_scope
from app.evaluate import service
from app.features.schema import model_keys
from app.gate import DerivedMetricsDisabled
from app.main import app
from app.metrics.multiplier import compute_all
from app.model.train import train
from app.models import DerivedMetric, Pattern
from app.patterns import discover
from app.patterns.discover import find_patterns
from app.synthetic.generator import EFFECTS, fake_thumbnail, generate


@pytest.fixture(scope="module")
def synthetic():
    generate()
    compute_all("synthetic")


@pytest.fixture(scope="module")
def report(synthetic):
    return train("synthetic")


def test_real_data_is_blocked_while_disabled():
    for call in (lambda: compute_all("public"), lambda: train("public"), lambda: discover.run("public"),
                 lambda: service.evaluate("public", [b""], ["t"], [], typical_views=10)):
        with pytest.raises(DerivedMetricsDisabled):
            call()


def test_median_multiplier_near_one(synthetic):
    with session_scope("synthetic") as db:
        value = db.scalar(select(func.percentile_cont(0.5).within_group(DerivedMetric.multiplier)))
    assert 0.8 < value < 1.25


def test_patterns_find_embedded_effects_and_nothing_else(synthetic):
    discover.run("synthetic")
    with session_scope("synthetic") as db:
        found = list(db.scalars(select(Pattern).where(Pattern.niche == "", Pattern.size_band == "")))
    singles = {p.signature for p in found if p.kind not in ("pair", "cluster")}
    assert set(EFFECTS) <= singles
    # "sem rosto" e "4+ palavras" são o outro lado dos efeitos (aparecem abaixo de 1)
    positive = {p.signature for p in found if p.lift > 1 and p.kind != "pair"}
    assert positive == set(EFFECTS)
    for pair in (p for p in found if p.kind == "pair" and p.lift > 1):
        assert set(pair.signature.split("&")) <= set(EFFECTS)
    assert find_patterns([]) == []


def test_model_passes_gates_and_ignores_engagement(report):
    assert not any("like" in k or "comment" in k for k in model_keys("full"))
    assert report["approved"] and report["promoted"], report["variants"]
    v = report["variants"]
    assert v["full"]["pairwise"] > v["title"]["pairwise"] > v["context"]["pairwise"]


def fake_extract(data):
    import random

    thumb = fake_thumbnail(random.Random(1))
    return thumb, None, "teste"


def test_channel_changes_views_not_features(report):
    args = ("synthetic", [b"img"], ["5 dicas sobre bolo"], [])
    small = service.evaluate(*args, typical_views=100, extract=fake_extract)
    large = service.evaluate(*args, typical_views=100_000, extract=fake_extract)
    a, b = small["combinations"][0], large["combinations"][0]
    assert a["reasons"] == b["reasons"] and a["multiplier"] == b["multiplier"]
    assert b["views"]["mid"] > a["views"]["mid"] * 900
    assert a["views"]["low"] <= a["views"]["mid"] <= a["views"]["high"]
    assert sum(s["chance"] for s in a["steps"]) == pytest.approx(1)
    assert f"views, mais provável perto de {service.br(a['views']['mid'])}." in a["summary"]
    assert service.evaluate(*args, channel_id="SYN00001", extract=fake_extract)["demo"]


def png(width=1280, height=720):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "red").save(buffer, "PNG")
    return buffer.getvalue()


def test_api(report, monkeypatch, clean_real):
    client = TestClient(app)
    assert client.get("/api/status").status_code == 401
    assert client.post("/api/login", json={"password": "errada"}).status_code == 401
    assert client.post("/api/login", json={"password": "senha-de-teste"}).status_code == 200
    assert client.get("/api/status").json()["model_ready"]
    monkeypatch.setattr("app.features.extractor.extract_thumbnail", fake_extract)
    form = {"titles": ["Meu título"], "typical_views": "1000"}
    ok = client.post("/api/evaluations", data=form, files=[("thumbnails", ("a.png", png()))])
    assert ok.status_code == 200, ok.text
    small = client.post("/api/evaluations", data=form, files=[("thumbnails", ("a.png", png(100, 100)))])
    assert small.status_code == 422
    link = client.put(f"/api/evaluations/{ok.json()['id']}/video", json={"url": "https://youtu.be/dQw4w9WgXcQ"})
    assert link.json()["video_id"] == "dQw4w9WgXcQ"
    listed = client.get("/api/videos", params={"sort": "multiplier"}).json()
    assert listed["demo"] and listed["videos"][0]["multiplier"] > 1
    real = client.get("/api/videos", params={"source": "real", "sort": "multiplier"}).json()
    assert not real["derived"]
    assert client.get("/api/patterns").status_code == 200
    assert client.get("/api/collection").json()["has_key"] is False
    assert client.post("/api/channels", json={"ref": "@x"}).status_code == 400
