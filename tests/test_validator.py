"""Tests for analyzer.validate_findings and merge_findings (Phase 4)."""

from analyzer import add_catalog_details, merge_findings, validate_findings

FILES = {"app.py": "import os\nos.system('ls ' + d)\nprint('ok')\n"}


def ai(**overrides):
    """Build an AI finding that is valid unless a field is overridden."""
    finding = {"type": "SEC03", "file": "app.py", "line": 2, "quoted_line": "os.system('ls ' + d)",
               "explanation": "AI says why", "safer_code": "subprocess.run([...])", "source": "AI (fake)"}
    return add_catalog_details({**finding, **overrides})


def test_valid_finding_is_kept():
    """A finding with a catalog type, a real file and a matching line passes."""
    kept, dropped = validate_findings([ai()], FILES)
    assert len(kept) == 1 and dropped == 0


def test_made_up_line_is_removed():
    """A finding pointing at a line that doesn't exist is dropped and counted."""
    kept, dropped = validate_findings([ai(line=999)], FILES)
    assert kept == [] and dropped == 1


def test_wrong_quote_unknown_file_and_unknown_type_are_removed():
    """Each kind of invented detail gets the finding removed."""
    bad = [ai(quoted_line="eval(x)"), ai(file="other.py"), ai(type="XSS99"), ai(line="two")]
    kept, dropped = validate_findings(bad, FILES)
    assert kept == [] and dropped == 4


def test_spaces_and_copied_line_prefix_are_ignored():
    """Extra spaces, or the "app.py:2 | " numbering copied by the AI, still count as a match."""
    kept, _ = validate_findings([ai(quoted_line="   os.system('ls ' + d)  "),
                                 ai(quoted_line="app.py:2 | os.system('ls ' + d)")], FILES)
    assert len(kept) == 2


def test_duplicates_merge_keeping_scanner_version_and_ai_explanation():
    """Same file, line and type from three checks become one finding listing all three sources."""
    prescan = add_catalog_details({"type": "SEC03", "file": "app.py", "line": 2, "quoted_line": "x",
                                   "explanation": "pre-scan says", "safer_code": "fix A", "source": "Pre-scan"})
    bandit = dict(prescan, explanation="bandit says", safer_code="", source="Bandit")
    merged = merge_findings([prescan, bandit], [ai()])
    assert len(merged) == 1
    assert merged[0]["source"] == "Pre-scan + Bandit + AI (fake)"
    assert merged[0]["explanation"] == "AI says why"
    assert merged[0]["quoted_line"] == "x"  # The scanner's copy is the one kept.


def test_different_lines_are_not_merged():
    """Findings on different lines stay separate."""
    assert len(merge_findings([ai()], [ai(line=3, quoted_line="print('ok')")])) == 2
