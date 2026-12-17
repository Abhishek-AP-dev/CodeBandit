"""Tests for scoring.py: the score formula, the floor at 0, and the grade boundaries."""

import pytest

from scoring import compute_score, explain_score, grade_for


def findings(high=0, medium=0, low=0):
    """Make a list of findings with the given number of each severity."""
    return [{"severity": "High"}] * high + [{"severity": "Medium"}] * medium + [{"severity": "Low"}] * low


def test_hand_calculation():
    """2 High, 1 Medium, 3 Low: 100 - 30 - 7 - 6 = 57, grade D."""
    result = compute_score(findings(high=2, medium=1, low=3))
    assert result["score"] == 57 and result["grade"] == "D"
    assert explain_score(result) == "100 - 2 High x 15 - 1 Medium x 7 - 3 Low x 2 = 57"


def test_no_findings_is_100_a():
    """Clean code scores 100 and gets an A."""
    assert compute_score([]) == {"score": 100, "grade": "A", "counts": {"High": 0, "Medium": 0, "Low": 0},
                                 "penalties": {"High": 0, "Medium": 0, "Low": 0}}


def test_score_never_goes_below_zero():
    """Eight High findings would be -20, but the score stops at 0."""
    result = compute_score(findings(high=8))
    assert result["score"] == 0 and result["grade"] == "F"
    assert "never go below 0" in explain_score(result)


@pytest.mark.parametrize("score, grade", [(100, "A"), (90, "A"), (89, "B"), (75, "B"), (74, "C"),
                                          (60, "C"), (59, "D"), (40, "D"), (39, "F"), (0, "F")])
def test_grade_boundaries(score, grade):
    """Each grade starts exactly at its boundary."""
    assert grade_for(score) == grade
