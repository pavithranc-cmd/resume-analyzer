from datetime import date

import pytest

from config import load_settings
from pipeline import extract_prompt


@pytest.mark.parametrize("name", ["extract_v3", "extract_v4"])
def test_no_placeholder_is_left_in_the_prompt(name):
    text = extract_prompt(name, date(2028, 3, 1))
    assert "March 2028" in text
    assert "{today}" not in text and "{year" not in text


def test_example_calculation_stays_right_in_later_years():
    assert "2024 to 2028 = 4 years" in extract_prompt("extract_v4", date(2028, 3, 1))


def test_prompt_name_cannot_be_a_path(monkeypatch):
    monkeypatch.setenv("EXTRACT_PROMPT", "../../secret")
    with pytest.raises(ValueError):
        load_settings()
