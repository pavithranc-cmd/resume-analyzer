import pytest

from json_prefix import json_prefix_state


@pytest.mark.parametrize("text", [
    '{}', '{"a": 1}', '{"a": [1, -2.5, 1e3], "b": {"c": null}}', '{"a": [true, false], "b": []}',
    r'{"a": "quote \" and \u00e9"}', ' { "a" : "b" } '])
def test_complete(text):
    assert json_prefix_state(text) == "complete"


def test_every_prefix_of_valid_json_is_partial():
    text = r'{"name": "A \"b\" \u00e9", "n": [1.5, -2, 1e3], "ok": true, "x": {"y": null}}'
    for i in range(1, len(text)):
        assert json_prefix_state(text[:i]) == "partial", text[:i]


@pytest.mark.parametrize("text", [
    'hello', '[1]', '{a', '{"a" 1', '{"a": x', '{"a": tru!', '{"a": 1]', '{"a": [1}', '{"a": 01',
    '{"a": 1.}', '{"a": "line\nbreak"', r'{"a": "\q', r'{"a": "\u00zz', '{"a": 1,}', '{} extra',
    '{' + ' ' * 20])
def test_invalid(text):
    assert json_prefix_state(text) == "invalid"
