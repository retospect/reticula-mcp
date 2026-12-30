"""Refresh the skill index shipped for clients of earlier releases."""

from __future__ import annotations

import json
from pathlib import Path

from mcp_dispatch import Registry

from reticula_mcp import host

TARGET = Path(host.__file__).parent / "plugins" / "reticula" / "skills" / "index.json"


def render(registry: Registry) -> str:
    """Include just the bundled plugin, even on an extended installation."""
    skills = {
        name: {
            "title": skill.title,
            "summary": skill.summary,
            "answers": skill.answers,
            "uses": skill.uses,
        }
        for name, skill in sorted(registry.skills.items())
        if skill.package == "reticula"
    }
    return json.dumps({"skills": skills}, indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    TARGET.write_text(render(host.build_registry()), encoding="utf-8")
