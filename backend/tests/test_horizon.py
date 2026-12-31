import math
from datetime import UTC, datetime, timedelta

from app.metrics import horizon


def channel(name: str, base: int) -> list[horizon.Item]:
    """Views crescem até 90 dias e param."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    ages = [7, 14, 30, 45, 90, 180, 365, 500] * 3
    return [horizon.Item(name, now - timedelta(days=a), a, round(base * math.sqrt(min(a, 90) / 30)))
            for a in ages]


def test_curve_recovers_growth_and_forecast_follows_channel_size():
    channels = {"a": channel("a", 1000), "b": channel("b", 50_000)}
    curve = horizon.build(channels)
    assert math.isclose(curve.factor(30, 90), math.sqrt(3), rel_tol=0.05)
    assert curve.factor(90, 365) >= 1

    normal, ratios = horizon.normal_at_30(channels["a"], curve)
    points = horizon.forecast(normal, ratios, curve)
    assert [p["days"] for p in points] == [30, 90, 365]
    assert math.isclose(points[0]["mid"], 1000, rel_tol=0.05)
    assert points[0]["mid"] < points[1]["mid"] <= points[2]["mid"]


def test_short_history_has_no_normal():
    curve = horizon.build({"a": channel("a", 1000)})
    assert horizon.normal_at_30(channel("a", 1000)[:4], curve) is None
