"""How Reticula has the library search the how-to guides (``host.skill_search``):
by meaning where the notes are found by meaning, by words where no model is
loaded, and with the model files of the notes' embedder."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from mcp_dispatch import _skill_meaning as meaning
from mcp_dispatch import command

from reticula_mcp import host

NO_MATCH = 'No skill matches.\nnext: get {"path": "skill/list"} lists them all'


@pytest.fixture
def loads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Where the library looked for the model, once for each time it loaded
    one. The model it gets finds every text as close as any other."""
    seen: list[str] = []

    def load() -> meaning._Embed:
        seen.append(os.environ.get("FASTEMBED_CACHE_PATH", ""))
        return lambda texts: [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(meaning, "_runtime", meaning._Runtime())
    monkeypatch.setattr(meaning, "_load", load)
    return seen


def guides(q: str) -> str:
    return command.answer(host.build_registry(), "search", {"q": q, "t": "skill"})


def test_with_the_hash_embedder_guides_are_found_by_words_and_no_model_is_loaded(
    monkeypatch: pytest.MonkeyPatch, loads: list[str]
) -> None:
    monkeypatch.setenv("RETICULA_EMBEDDER", "hash")
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", "")
    assert host.skill_search() == "words"
    said = guides("share a hub")
    assert said.startswith("- share-a-hub (reticula): ")
    assert "model was unavailable" not in said
    assert guides("labrador") == NO_MATCH
    assert loads == []
    assert os.environ["FASTEMBED_CACHE_PATH"] == ""


@pytest.mark.parametrize("embedder", ["auto", "fastembed"])
def test_with_a_model_guides_are_found_by_meaning_from_the_notes_model_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, loads: list[str], embedder: str
) -> None:
    monkeypatch.setenv("RETICULA_EMBEDDER", embedder)
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", "")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert host.skill_search() == "meaning"
    # no word of a guide, and the model finds them all close: five are named
    said = guides("labrador")
    assert said.count("(reticula): ") == 5
    assert loads == [str(tmp_path / "reticula" / "fastembed")]


def test_a_model_directory_that_is_set_stays_as_it_is(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, loads: list[str]
) -> None:
    # the image sets it, with the model inside and no network
    monkeypatch.setenv("RETICULA_EMBEDDER", "fastembed")
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", str(tmp_path / "image"))
    guides("labrador")
    assert loads == [str(tmp_path / "image")]
