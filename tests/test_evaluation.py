"""The metric itself is code, so it is tested too."""
import sys

import pytest

import evaluate as ev

GOLD = {"expected": [["Python"], ["PostgreSQL", "Postgres"], ["Git"]], "optional": ["REST APIs"]}


def test_compare_skills():
    got = ["python (basic)", "Postgres", "PostgreSQL", "REST APIs", "2023"]
    assert ev.compare_skills(got, GOLD) == (["Python", "PostgreSQL"], ["2023"], ["Git"])


def test_no_output_misses_everything():
    assert ev.compare_skills([], GOLD) == ([], [], ["Python", "PostgreSQL", "Git"])


def test_fact_checks():
    facts = {"name": None, "years": [5, 6]}
    assert ev.fact_checks({"candidate_name": "C-1", "years_of_experience": 5.5}, facts) == {"name": False, "years": True}
    assert ev.fact_checks({"candidate_name": None, "years_of_experience": 2017}, facts) == {"name": True, "years": False}
    assert ev.fact_checks(None, facts) == {"name": False, "years": False}


def test_score_difference():
    assert ev.score_difference([(80, 90), (70, 70)]) == 5
    assert ev.score_difference([]) is None


def test_golden_set_is_complete():
    assert len(ev.GOLD["golden"]) == 8
    for part in ("golden", "holdout"):
        assert set(ev.GOLD[part]) <= set(ev.FACTS)


def test_known_answers_give_the_hand_checked_counts():
    e = ev.evaluate("golden", "extract_v3", "day4")
    assert (e["tp"], e["fp"], e["fn"]) == (65, 5, 19)
    assert e["precision"] == pytest.approx(0.93, abs=0.005)


def test_report_runs(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["evaluate.py", "-v"])
    ev.main()
    out = capsys.readouterr().out
    assert "extract_v3" in out and "Score difference" in out
