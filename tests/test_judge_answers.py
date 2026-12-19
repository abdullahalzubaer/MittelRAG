"""The points and the choice in step 5b, without calling a model."""

import importlib.util

from mittelrag import ROOT

spec = importlib.util.spec_from_file_location("judge_answers", ROOT / "scripts" / "05b_judge.py")
step = importlib.util.module_from_spec(spec)
spec.loader.exec_module(step)


def test_outcome_of_a_question():
    assert step.outcome(True, True, [True, True]) == "right"
    assert step.outcome(True, True, [False, False]) == "wrong"
    assert step.outcome(True, True, [True, False]) == "uncertain"
    assert step.outcome(True, True, [False, None]) == "uncertain"
    assert step.outcome(True, True, [None, None]) == "uncertain"
    assert step.outcome(True, False, []) == "unanswered"
    assert step.outcome(False, False, []) == "right"
    assert step.outcome(False, True, []) == "wrong"


def test_nearly_equal_models_are_sorted_by_unsupported_answers():
    table = [{"model": "a", "points": 0.50, "unsupported": 0.2}, {"model": "b", "points": 0.49, "unsupported": 0.1},
             {"model": "c", "points": 0.40, "unsupported": 0.0}]
    assert step.ranking(table) == ["b", "a", "c"]
