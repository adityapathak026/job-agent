from app.llm.openrouter import extract_json


def test_extract_json_variants():
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('Sure! ```json\n{"a": [1,2]}\n```') == {"a": [1, 2]}
    assert extract_json('Here you go: {"scores": [{"i": 0}]} hope it helps') == {"scores": [{"i": 0}]}
    assert extract_json("no json here") is None
