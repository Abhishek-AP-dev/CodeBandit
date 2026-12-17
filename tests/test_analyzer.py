"""Tests for the parts of analyzer.py that don't call the AI."""

import pytest

from analyzer import add_catalog_details, number_lines, parse_findings, sort_by_severity


def test_number_lines_adds_file_and_line():
    """Each line gets a "<file>:<line> | " prefix starting at 1."""
    assert number_lines("a = 1\nb = 2", "x.py") == "x.py:1 | a = 1\nx.py:2 | b = 2"


def test_parse_findings_reads_json_and_fenced_json():
    """Plain JSON and JSON wrapped in a ```json fence both parse."""
    reply = '{"findings": [{"type": "SEC03", "line": 3}]}'
    assert parse_findings(reply) == [{"type": "SEC03", "line": 3}]
    assert parse_findings("```json\n" + reply + "\n```") == [{"type": "SEC03", "line": 3}]


def test_parse_findings_rejects_bad_replies():
    """Text that isn't JSON, or JSON without a findings list, raises ValueError."""
    with pytest.raises(ValueError):
        parse_findings("Sure! Here are the issues...")
    with pytest.raises(ValueError):
        parse_findings('{"issues": []}')


def test_severity_comes_from_catalog_and_sorts_high_first():
    """Severity is set from catalog.py and findings sort High, Medium, Low."""
    findings = [
        add_catalog_details({"type": "SEC10", "line": 1}),
        add_catalog_details({"type": "SEC08", "line": 2}),
        add_catalog_details({"type": "SEC03", "line": 9}),
    ]
    assert [f["severity"] for f in sort_by_severity(findings)] == ["High", "Medium", "Low"]


def test_type_with_full_name_is_cut_down_to_the_id():
    """A type like "SEC01 Hard-coded secret (CWE-798)" becomes "SEC01" and gets its catalog severity."""
    finding = add_catalog_details({"type": "SEC01 Hard-coded secret (CWE-798)", "line": 1})
    assert finding["type"] == "SEC01"
    assert finding["severity"] == "High"
