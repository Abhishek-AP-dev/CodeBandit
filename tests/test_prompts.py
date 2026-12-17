"""Prompt check (its own Jenkins stage): every system prompt exists and the analysis prompt lists the whole catalog."""

import re

import prompts
from analyzer import build_system_prompt
from catalog import CATALOG

PROMPT_NAMES = ["ANALYSIS_SYSTEM_PROMPT", "TEST_PLAN_SYSTEM_PROMPT", "HARNESS_SYSTEM_PROMPT",
                "SANITIZER_SYSTEM_PROMPT", "CHAT_SYSTEM_PROMPT"]


def test_all_five_system_prompts_exist():
    """Each of the five prompts is a non-empty string, and no other *_SYSTEM_PROMPT has appeared unchecked."""
    for name in PROMPT_NAMES:
        assert isinstance(getattr(prompts, name, None), str) and getattr(prompts, name).strip(), name
    assert sorted(n for n in dir(prompts) if n.endswith("_SYSTEM_PROMPT")) == sorted(PROMPT_NAMES)


def test_every_prompt_uses_icco_format():
    """Every prompt has the four ICCO parts: Instruction, Context, Constraints, Output."""
    for name in PROMPT_NAMES:
        text = getattr(prompts, name)
        for part in ("INSTRUCTION", "CONTEXT", "CONSTRAINTS", "OUTPUT"):
            assert part in text, f"{name} is missing {part}"


def test_formatted_analysis_prompt_lists_every_catalog_id():
    """The prompt the AI actually receives names all catalog IDs, and has no unfilled placeholder."""
    text = build_system_prompt()
    for issue in CATALOG:
        assert issue["id"] in text, issue["id"]
    assert not re.search(r"\{catalog\}", text)
