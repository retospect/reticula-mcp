"""Acceptance line 5: the shipped instruction files are short and only name
calls that the dispatcher accepts."""

from __future__ import annotations

from pathlib import Path

from reticula_mcp import host
from reticula_mcp.content import bootstrap
from reticula_mcp.dispatch import Bound
from reticula_mcp.dispatch.skills import example_calls

INSTRUCTIONS_DIR = (
    Path(__file__).parents[2] / "src" / "reticula_mcp" / "content" / "instructions"
)


def test_there_is_a_starter_and_a_few_how_tos():
    slugs = [i.slug for i in bootstrap.shipped_instructions()]
    assert "starter" in slugs
    # a few: six since tagging, onboarding and finding a person (0.3.0);
    # each one more is a note an assistant has to find, so a seventh needs
    # a reason
    assert 2 <= len([s for s in slugs if s.startswith("howto-")]) <= 6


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
    assert checked >= 12


def test_instruction_files_use_plain_punctuation():
    for path in INSTRUCTIONS_DIR.glob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert "—" not in text and "–" not in text, path.name
        assert all(ord(ch) < 0x2000 for ch in text), f"{path.name}: non-text symbol"
