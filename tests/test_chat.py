"""Tests for chat.py: what goes into the chat message, and that only the recent turns are sent."""

import json

import fake_ai_client

import chat

FILES = {"app.py": "import os\nname = input()\nopen('uploads/' + name)\n", "shop/db.py": "q = 1\n"}
FINDINGS = [
    {"type": "SEC06", "name": "Path traversal", "severity": "High", "file": "app.py", "line": 3,
     "quoted_line": "open('uploads/' + name)", "source": "AI", "explanation": "x", "safer_code": "y"},
    {"type": "SEC02", "name": "SQL injection", "severity": "High", "file": "shop/db.py", "line": 1,
     "quoted_line": "q = 1", "source": "Bandit", "explanation": "x", "safer_code": "y"},
]


def test_findings_are_numbered_like_the_table():
    """Finding numbers in the JSON start at 1, in the same order as the table on the page."""
    rows = json.loads(chat.compact_findings(FINDINGS))
    assert [(r["number"], r["type"], r["file"], r["line"]) for r in rows] == [
        (1, "SEC06", "app.py", 3), (2, "SEC02", "shop/db.py", 1)]


def test_finding_number_and_file_name_pick_the_code():
    """"Finding 2" sends that finding's file; naming a file (even without its folder) sends it too."""
    big = {name: text * 2000 for name, text in FILES.items()}  # Too big to send whole.
    assert chat.mentioned_files("Explain finding 2 and show the fix", big, FINDINGS) == ["shop/db.py"]
    assert chat.mentioned_files("what does db.py do?", big, FINDINGS) == ["shop/db.py"]
    assert chat.mentioned_files("hello", big, FINDINGS) == []
    assert chat.mentioned_files("hello", FILES, FINDINGS) == list(FILES)  # Small project: all of it.


def test_only_the_last_six_turns_are_sent():
    """Older turns are left out of the message, so long chats stay small."""
    history = [{"role": "user", "content": f"question {n}"} for n in range(10)]
    message = chat.build_chat_message("next?", history, FILES, FINDINGS)
    assert "question 3" not in message and "question 4" in message and "question 9" in message
    assert "app.py:3 | open('uploads/' + name)" in message  # The code is line-numbered.


def test_ask_uses_chat_prompt_and_higher_temperature():
    """The chat call uses CHAT_SYSTEM_PROMPT at temperature 0.4 and returns the AI's answer."""
    answer = chat.ask_about_report("Explain finding 1", [], FILES, FINDINGS)
    assert answer == "Finding 1 is a path traversal in app.py line 3."
    call = fake_ai_client.calls[-1]
    assert call["temperature"] == 0.4 and chat.REFUSAL in call["system_prompt"]
