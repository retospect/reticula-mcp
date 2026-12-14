"""Installed dispatch workflows against disposable PostgreSQL databases."""

from contextlib import contextmanager
from uuid import uuid4

import pytest
from mcp_dispatch import check
from mcp_dispatch.dispatch import local_host

from reticula_mcp import accounts, host
from reticula_mcp.db import connect
from reticula_mcp.db.migrate import migrate
from tests.conftest import PASSWORD, _admin_url, _create_db, _drop_db


@contextmanager
def make():
    """Use the operator's call context with a new database for every case."""
    admin = _admin_url()
    name = f"reticule_scenario_{uuid4().hex}"
    url = _create_db(admin, name)
    try:
        with connect(url) as conn:
            migrate(conn)
        with connect(url) as conn:
            me = accounts.create_account(conn, "ada@example.com", PASSWORD, "ada")
        with pytest.MonkeyPatch.context() as environment:
            environment.setenv("RETICULA_DATABASE_URL", url)
            environment.setenv(host.AS, "ada@example.com")
            yield local_host(host.shell), (url, me)
    finally:
        _drop_db(admin, name)


def saved(fixture):
    url, me = fixture
    with connect(url) as conn:
        return conn.execute(
            "SELECT address, text FROM node WHERE author_account_id = %s "
            "AND kind = 'note' ORDER BY id",
            (me.id,),
        ).fetchall()


def remember(send, fixture):
    text = "Keep the weekly review on Wednesday"
    (written,) = send("create", {"path": "reticula/put", "text": text})
    assert written.status == "committed" and written.receipt
    (note,) = saved(fixture)
    assert note["text"] == text
    (read,) = send("get", {"path": "reticula/get", "ref": note["address"]})
    assert read.status == "read" and text in read.payload
    assert read.receipt is None


def wrong_tool(send, fixture):
    (result,) = send("get", {"path": "reticula/put", "text": "refuse this"})
    assert result.status == "refused" and result.error == "BadInput"
    assert result.receipt is None and saved(fixture) == []


def disabled(send, fixture):
    url, me = fixture
    with connect(url) as conn:
        accounts.set_status(conn, me, "disabled")
    (result,) = send("create", {"path": "reticula/put", "text": "refuse this"})
    assert result.status == "refused" and result.error == "Forbidden"
    assert result.receipt is None and saved(fixture) == []


provider = (
    {
        ("memory", "save-and-read"): remember,
        ("memory", "wrong-tool"): wrong_tool,
        ("memory", "disabled-account"): disabled,
    },
    make,
)


@pytest.mark.contract
def test_installed_scenarios():
    """Exercise installed actions and verify durable state across connections."""
    rows = check.check_scenarios(host.installed(), *provider)
    assert len(rows) == len(provider[0])
    assert all(row["outcome"] == "passed" for row in rows), rows
