import numpy as np

from app.evaluate import service
from app.model import pairwise


def test_saved_comparator_ranks_like_the_tested_model(tmp_path):
    rng = np.random.default_rng(1)
    rows = []
    for i in range(60):
        attrs = rng.normal(size=len(pairwise.ATTRIBUTES))
        rows.append({"channel": f"c{i % 3}", "age": 100.0, "y": float(attrs[0]), "attrs": list(attrs),
                     "thumb": rng.normal(size=8), "title": rng.normal(size=8)})
    transform, weights = pairwise.fit(rows, True, 4, 0.1)
    pairwise.save(tmp_path, transform, weights, 0.6)
    comparator = pairwise.Comparator(pairwise.joblib.load(tmp_path / pairwise.MODEL_FILE))
    named = [dict(zip(pairwise.ATTRIBUTES, r["attrs"], strict=True)) | {"thumb": r["thumb"], "title": r["title"]}
             for r in rows[:5]]
    np.testing.assert_allclose(comparator.scores(named), transform(rows[:5]) @ weights, rtol=1e-5)


def test_ranking_orders_every_combination():
    class Fake:
        accuracy = 0.6

        def scores(self, rows):
            return [r["thumb"][0] + r["title"][0] for r in rows]

    thumbs = [({}, [0.0], ""), ({}, [10.0], "")]
    result = service.rank_options(Fake(), thumbs, ["a", "bb"], [], 600, embed=lambda t: [float(len(t))])
    assert result["order"][0] == {"thumbnail": 1, "title": 1}
    assert len(result["order"]) == 4
    assert service.rank_options(Fake(), thumbs[:1], ["a"], [], 600) is None
