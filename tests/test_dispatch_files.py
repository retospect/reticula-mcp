"""Package defaults are read-only and separate from account memory."""

from importlib import resources

import pytest
from mcp_dispatch import check, package_file_plugin

from reticula_mcp import accounts, host
from reticula_mcp.db import connect
from tests.auth_support import run_mcp, start_live
from tests.conftest import PASSWORD

NAMES = ("reticula/templates/decision.md", "reticula/templates/open-questions.md")


def test_packaged_templates_are_exact_and_unindexed():
    """Only intended public templates belong in the file directory."""
    files = host.installed().registry.files
    assert files.names("reticula") == NAMES
    assert files.snapshot("reticula") == {}
    root = resources.files("reticula_mcp.plugins.reticula") / "files"
    for name in NAMES:
        original = (root / name.split("/", 1)[1]).read_bytes()
        assert original.startswith(b"# ")
        assert files.read_text(name) == original.decode("utf-8")


@pytest.mark.contract
def test_package_reader_over_mcp(fresh_db_url, monkeypatch):
    """An opted-in host lists and reads templates without writing any note."""
    preview = host.dispatch()
    preview.add("package-file", package_file_plugin(preview.registry.read_tool))
    assert not check.problems(preview)
    monkeypatch.setattr(host, "installed", lambda: preview)

    async def work(session, init):
        async def read(**args):
            result = await session.call_tool(
                "get", {"path": "package-file/get", **args}
            )
            (item,) = result.structuredContent["items"]
            assert item["receipt"] is None
            assert result.isError == (item["status"] == "refused")
            return item

        assert len((await session.list_tools()).tools) == 5
        guides = await session.call_tool(
            "search", {"t": "skill", "q": "template file supplied with a package"}
        )
        assert guides.content[0].text.startswith("- find-package-files ")
        how = await session.call_tool(
            "get", {"path": "skill/get", "name": "find-package-files"}
        )
        assert "package-file/get" in how.content[0].text
        assert NAMES[0] in how.content[0].text
        listing = await read(id="reticula")
        assert listing == await read()
        assert listing["payload"].splitlines() == [f"{n} [directory]" for n in NAMES]
        for name in NAMES:
            answer = await read(id=name)
            assert answer["status"] == "read"
            assert answer["payload"] == preview.registry.files.read_text(name)
        for name in ("reticula/skills/index.json", "reticula/templates/missing.md"):
            assert (await read(id=name))["error"] == "NotFound"

    with start_live(fresh_db_url) as live:
        with connect(fresh_db_url) as conn:
            account = accounts.create_account(conn, "templates@example.com", PASSWORD)
            token = accounts.mint_token(conn, account, "templates")
        before = live.sql("SELECT count(*) FROM record")
        run_mcp(live, token, work)
        assert live.sql("SELECT count(*) FROM record") == before
