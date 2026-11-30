"""Acceptance line 5: the shipped instruction files are short and only name
calls that the dispatcher accepts. One instruction ships as a note, the
starter; the how-to guides are skills of the shipped plugin, and what is
demanded of a file here is demanded of them in tests/test_skills.py."""

from __future__ import annotations

from pathlib import Path

from mcp_dispatch import Bound
from mcp_dispatch.skills import example_calls

from reticula_mcp import host
from reticula_mcp.content import bootstrap

SRC = Path(__file__).parents[2] / "src" / "reticula_mcp"
INSTRUCTIONS_DIR = SRC / "content" / "instructions"
SKILLS_DIR = SRC / "plugins" / "reticula" / "skills"


def test_there_is_a_starter_and_a_few_how_tos():
    # the one text that ships as a note: `start` shows it
    assert [i.slug for i in bootstrap.shipped_instructions()] == ["starter"]
    assert [f.name for f in INSTRUCTIONS_DIR.glob("*.md")] == ["starter.md"]
    # the how-tos are files of the plugin, by the names they had as notes
    # without the "howto-" in front
    how_tos = sorted(f.stem for f in SKILLS_DIR.glob("*.md"))
    assert how_tos == sorted(host.build_registry().skills)
    assert not [name for name in how_tos if name.startswith("howto")]
    # a few: six since tagging, onboarding and finding a person (0.3.0);
    # each one more is a line of every `start`, so a seventh needs a reason
    assert 2 <= len(how_tos) <= 6


def test_every_instruction_file_is_under_80_lines():
    files = sorted(INSTRUCTIONS_DIR.glob("*.md"))
    assert files
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        assert len(lines) < 80, path.name
        assert lines[0].startswith("# "), f"{path.name} needs a '# Title' first line"


def test_instructions_only_name_calls_that_the_dispatcher_accepts():
    registry = host.build_registry()
    checked = 0
    for item in bootstrap.shipped_instructions():
        for tool, arguments in example_calls(item.text):
            found = registry.resolve(tool, arguments)
            assert isinstance(found, Bound), f"{item.slug}: {arguments}"
            checked += 1
    # the starter alone; the calls of the how-tos are counted with the skills
    assert checked >= 7


def test_the_starter_names_the_search_for_guides_and_the_call_that_reads_one():
    text = bootstrap.starter_instruction().text
    shown = list(example_calls(text))
    assert ("search", {"q": "<the task>", "t": "skill"}) in shown
    assert ("get", {"path": "skill/get", "name": "<name>"}) in shown
    # and no longer the search for instruction notes, of which one is left
    assert ("search", {"q": "<words>", "t": "instruction"}) not in shown
    assert "howto" not in text


def test_instruction_files_use_plain_punctuation():
    for path in INSTRUCTIONS_DIR.glob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert "—" not in text and "–" not in text, path.name
        assert all(ord(ch) < 0x2000 for ch in text), f"{path.name}: non-text symbol"
