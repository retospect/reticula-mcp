"""How Reticula has the library search the how-to guides (``host.skill_search``):
by meaning where the notes are found by meaning, by words where no model is
loaded, and with the model files of the notes' embedder."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from mcp_dispatch import command, skills

from reticula_mcp import host

NO_MATCH = 'No skill matches.\nnext: get {"path": "skill/list"} lists them all'


@pytest.fixture
def loads() -> Iterator[list[tuple[str, int]]]:
    """Every embedder invocation as ``(FASTEMBED_CACHE_PATH, batch_size)``.
    The fake embedder scores every text identically so semantic search returns
    all guides regardless of vocabulary."""
    seen: list[tuple[str, int]] = []

    def embed(texts: list[str]) -> list[list[float]]:
        seen.append((os.environ.get("FASTEMBED_CACHE_PATH", ""), len(texts)))
        return [[1.0, 0.0] for _ in texts]

    skills.configure_meaning(embedder=embed)
    try:
        yield seen
    finally:
        skills.reset_meaning()


def guides(q: str) -> str:
    return command.answer(host.build_registry(), "search", {"q": q, "t": "skill"})


def test_with_the_hash_embedder_guides_are_found_by_words_and_no_model_is_loaded(
    monkeypatch: pytest.MonkeyPatch, loads: list[tuple[str, int]]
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
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    loads: list[tuple[str, int]],
    embedder: str,
) -> None:
    monkeypatch.setenv("RETICULA_EMBEDDER", embedder)
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", "")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert host.skill_search() == "meaning"
    # no word of a guide, and the model finds them all close: five are named
    reg = host.build_registry()
    said = command.answer(reg, "search", {"q": "labrador", "t": "skill"})
    assert said.count("(reticula): ") == 5
    expected_dir = str(tmp_path / "reticula" / "fastembed")
    assert len(loads) == 2
    assert {path for path, _ in loads} == {expected_dir}
    assert loads[0][1] > len(reg.skills) and loads[1][1] == 1
    # a second query reuses cached document vectors (only embeds the query)
    command.answer(reg, "search", {"q": "poodle", "t": "skill"})
    assert len(loads) == 3 and loads[2] == (expected_dir, 1)


def test_a_model_directory_that_is_set_stays_as_it_is(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, loads: list[tuple[str, int]]
) -> None:
    # the image sets it, with the model inside and no network
    monkeypatch.setenv("RETICULA_EMBEDDER", "fastembed")
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", str(tmp_path / "image"))
    guides("labrador")
    assert loads and {path for path, _ in loads} == {str(tmp_path / "image")}
