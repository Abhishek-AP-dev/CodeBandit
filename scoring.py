"""Works out the security score and grade from the findings, using fixed rules instead of the AI."""

PENALTY = {"High": 15, "Medium": 7, "Low": 2}  # Points taken off per finding.
GRADES = [(90, "A"), (75, "B"), (60, "C"), (40, "D")]  # Minimum score for each grade.


def grade_for(score: int) -> str:
    """Return the letter grade for a score: A (90+), B (75+), C (60+), D (40+), otherwise F."""
    for minimum, letter in GRADES:
        if score >= minimum:
            return letter
    return "F"


def compute_score(findings: list[dict]) -> dict:
    """Return the score (100 minus penalties, never below 0), the grade and the breakdown behind it."""
    counts = {severity: 0 for severity in PENALTY}
    for finding in findings:
        if finding.get("severity") in counts:
            counts[finding["severity"]] += 1
    penalties = {severity: counts[severity] * PENALTY[severity] for severity in PENALTY}
    score = max(0, 100 - sum(penalties.values()))
    return {"score": score, "grade": grade_for(score), "counts": counts, "penalties": penalties}


def explain_score(result: dict) -> str:
    """Write the calculation out in words, e.g. "100 - 3 High x 15 - 1 Low x 2 = 53"."""
    parts = [f"{result['counts'][s]} {s} x {PENALTY[s]}" for s in PENALTY if result["counts"][s]]
    if not parts:
        return "100 (no findings)"
    raw = 100 - sum(result["penalties"].values())
    floor_note = " (scores never go below 0)" if raw < 0 else ""
    return f"100 - {' - '.join(parts)} = {result['score']}{floor_note}"
