from datetime import UTC, datetime, timedelta

from app.metrics.multiplier import VideoRow, compute_channel

NOW = datetime(2026, 12, 30, tzinfo=UTC)


def row(i, days, views, **extra):
    return VideoRow(f"v{i}", NOW - timedelta(days=days), views, **extra)


def test_hand_calculated_multiplier():
    videos = [row(i, 200 - i, v, likes=10) for i, v in enumerate([100, 200, 300, 400, 500])]
    videos.append(row(5, 100, 900, likes=45))
    [metric] = compute_channel(videos, NOW)
    assert metric.video_id == "v5"
    assert metric.channel_normal == 300
    assert metric.multiplier == 3
    assert metric.likes_per_k == 50
    assert metric.comments_per_k is None


def test_only_previous_ten_videos_count():
    videos = [row(i, 300 - i, 10_000 if i < 5 else 100) for i in range(15)]
    videos.append(row(15, 60, 200))
    videos.append(row(16, 40, 1_000_000))  # posterior: não entra no normal do v15
    metrics = {m.video_id: m for m in compute_channel(videos, NOW)}
    assert metrics["v15"].channel_normal == 100


def test_exclusions_and_day28():
    base = [row(i, 200 - i, 100, views_day28=50) for i in range(5)]
    assert compute_channel(base + [row(9, 10, 500)], NOW) == []  # novo demais
    assert compute_channel(base + [row(9, 90, 500, changed=True)], NOW) == []  # trocou a capa
    [metric] = compute_channel(base + [row(9, 90, 500, views_day28=100)], NOW)
    assert (metric.basis, metric.multiplier) == ("day28", 2)
