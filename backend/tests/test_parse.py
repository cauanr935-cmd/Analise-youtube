from app.collector import parse
from app.features.title import text_title_overlap, title_features


def test_duration_and_shorts():
    assert parse.parse_duration("PT1H2M3S") == 3723
    assert parse.parse_duration("P0D") == 0
    base = {"snippet": {}, "contentDetails": {"duration": "PT3M"}}
    assert not parse.is_collectable(base)
    assert parse.is_collectable(base | {"contentDetails": {"duration": "PT3M1S"}})
    assert not parse.is_collectable(base | {"liveStreamingDetails": {}})


def test_hidden_counts_are_empty_not_zero():
    assert parse.optional_int({}, "likeCount") is None
    assert parse.optional_int({"likeCount": "0"}, "likeCount") == 0


def test_video_id():
    for url in ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://youtu.be/dQw4w9WgXcQ?t=1", "dQw4w9WgXcQ"):
        assert parse.video_id_from(url) == "dQw4w9WgXcQ"
    assert parse.video_id_from("https://example.com") is None


def test_title_features():
    f = title_features("7 erros que NINGUÉM conta? #viral")
    assert (f["title_has_number"], f["title_is_question"], f["title_is_list"]) == (1, 1, 1)
    assert f["title_curiosity"] == 1
    assert f["hashtag_count"] == f["hashtag_generic_count"] == f["hashtag_in_title"] == 1
    assert title_features("Jardim")["title_urgency"] == 0  # "já" não casa dentro de palavra
    assert text_title_overlap("ERRO FATAL", "O erro fatal do iniciante") == 1.0
