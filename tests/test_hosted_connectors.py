"""Public connector IDs and dynamic registration against the real OAuth app."""

import pytest

from tests.auth_support import Assistant, start_live

HOSTS = (
    "claude.ai",
    "claude.com",
    "www.perplexity.ai",
    "enterprise.perplexity.ai",
    "chatgpt.com",
    "antigravity.google",
    "vscode.dev",
)


@pytest.mark.parametrize(
    "client_id,uri",
    [
        ("reticule-claude", "https://claude.ai/api/mcp/auth_callback"),
        (
            "reticule-perplexity",
            "https://www.perplexity.ai/rest/connections/oauth_callback",
        ),
        (
            "reticule-perplexity",
            "https://enterprise.perplexity.ai/rest/connections/oauth_callback",
        ),
        ("", "https://chatgpt.com/connector/oauth/xyz_12-a"),
        ("", "https://chatgpt.com/connector_platform_oauth_redirect"),
        ("", "https://antigravity.google/oauth-callback"),
        ("", "https://vscode.dev/redirect"),
    ],
)
def test_hosted_connector(fresh_db_url, client_id, uri):
    with start_live(fresh_db_url, known_clients=HOSTS) as live:
        app = Assistant(live, redirect_uri=uri, client_id=client_id)
        if not client_id:
            assert app.register().status_code == 201
        assert app.authorize(redirect_uri=uri + "/wrong").status_code == 400
        auth = app.authorize()
        assert auth.status_code == 302
        page = app.open_page(auth.headers["location"], "signup")
        done = app.submit(
            page, mode="signup", email="connect@example.com", handle="connecttest"
        )
        assert app.exchange(app.code(done)).status_code == 200
        other = Assistant(live, redirect_uri=uri)
        assert other.register().status_code == 201
        assert other.client_id.startswith("c_")
        app.close()
        other.close()


def test_hosts_are_opt_in_and_paths_are_restricted(fresh_db_url):
    with start_live(fresh_db_url) as live:
        app = Assistant(
            live,
            client_id="reticule-perplexity",
            redirect_uri="https://www.perplexity.ai/rest/connections/oauth_callback",
        )
        assert app.authorize().status_code == 400
        assert app.register().status_code == 400
        app.close()
        for uri in (
            "https://antigravity.google/oauth-callback",
            "https://vscode.dev/redirect",
        ):
            app = Assistant(live, redirect_uri=uri)
            assert app.register().status_code == 400
            app.close()
    with start_live(fresh_db_url, known_clients=HOSTS) as live:
        for uri in (
            "https://chatgpt.com/connector/oauth/",
            "https://chatgpt.com/connector/oauth/a?extra=1",
            "https://x.chatgpt.com/connector/oauth/a",
            "https://www.perplexity.ai/another",
            "https://example.net/rest/connections/oauth_callback",
            "https://antigravity.google/oauth-callback/other",
            "https://sub.antigravity.google/oauth-callback",
            "https://antigravity.google/oauth-callback?other",
            "https://vscode.dev/redirect?extra",
            "https://sub.vscode.dev/redirect",
        ):
            app = Assistant(live, redirect_uri=uri)
            assert app.register().status_code == 400
            app.close()


def test_connection_prompts_and_stories():
    from reticula_mcp.web.texts import FRONT, connect

    body = connect("https://reticule.tech", hosted=True)
    for client in (
        "Claude.ai",
        "Codex CLI",
        "Claude Code",
        "Kimi Code",
        "Gemini CLI",
        "ChatGPT",
        "Perplexity",
        "Antigravity",
        "Cursor",
        "VS Code",
        "Copilot",
    ):
        assert client in body
    assert "reticule-claude" in body and "reticule-perplexity" in body
    assert "precis-claude" not in body
    assert body.count("without printing my notes") == 8
    assert body.count('data-copy="Claude client ID"') == 1
    assert body.count('data-copy="Perplexity client ID"') == 2
    assert 'data-copy="MCP URL"><code>https://reticule.tech/mcp</code>' in body
    assert body.count('class="copy-block"') == 18
    assert body.count("https://reticule.tech/mcp") >= 9
    assert "reticule-perplexity" not in connect("http://localhost:8787")
    assert FRONT.count("<svg") == 2
    assert "Team setup<span>Coming soon" in FRONT
    assert "<script" not in FRONT + body


def test_benchmark_and_evidence(fresh_db_url):
    from statistics import median

    with start_live(fresh_db_url) as live, live.http() as http:
        page = http.get("/results").text
        data = http.get("/benchmark.json").json()
        assert "Retrieval-augmented generation (RAG)" in page
        assert 'id="walk"' in page and 'href="/results#walk"' in http.get("/").text
        assert data["runs_total"] == sum(c["runs"] for c in data["cells"])
        assert "1,440 runs" in page and "10,000 notes</th>" in page
        assert "not run" in page and "<polyline" not in page
        from html import escape

        example = data["retrieval"]["example"]
        assert example["same_reply_at_all_sizes"] is True
        assert 'id="lookup-example"' in page and 'id="database-choice"' in page
        assert "We chose PostgreSQL for Reticule." in page
        assert len(example["notes"]) == 66
        plain = page.replace("<mark>", "").replace("</mark>", "")
        assert escape("\n".join(example["notes"])) in plain
        assert escape(example["reply"]) in plain
        rows = data["retrieval"]["rows"]
        assert [r["size"] for r in rows] == [66, 200, 500, 750, 1000]
        for row in rows:
            assert len(row["reply_tokens"]) == len(row["matches"]) == 10
            assert row["median_reply"] == median(row["reply_tokens"])
        assert page.count("<meter") == sum(
            len(c["per_question"]) for c in data["cells"]
        ) + 2 * len(rows)


def test_provider_and_client_choices():
    import re
    from html import unescape

    from reticula_mcp.web.texts import connect

    hosted = connect("https://reticule.tech", hosted=True)
    names = re.findall(r'<input type="radio" name="([^"]+)"', hosted)
    assert names.count("provider") == 6
    assert set(names) == {
        "provider",
        "claude",
        "openai",
        "kimi",
        "google",
        "perplexity",
        "other",
    }
    assert len(names) == len(re.findall(r'<label for="', hosted)) == 27
    ids = re.findall(r' id="([^"]+)"', hosted)
    assert len(set(ids)) == len(ids)
    for target in re.findall(
        r'(?:aria-controls|aria-labelledby|for)="([^"]+)"', hosted
    ):
        assert target in ids
    for name in set(names):
        assert len(re.findall(f'name="{name}"[^>]+ checked>', hosted)) == 1
    assert "agy mcp add --type http reticule https://reticule.tech/mcp" in hosted
    assert "/mcp-config login reticule" in hosted
    assert '"serverUrl": "https://reticule.tech/mcp"' in unescape(hosted)
    assert "share MCP" in hosted and "web-only" in hosted
    local = connect("http://localhost:8787")
    assert "https://reticule.tech/mcp" not in local
    assert "https://antigravity.google/" not in local
    assert "https://code.visualstudio.com/" not in local
    assert "reticule-perplexity" not in local and "ChatGPT web" not in local


def test_site_brand_and_checklist():
    import re
    from html import unescape

    from reticula_mcp.web import guide, results, slides, texts

    pages = [
        texts.FRONT,
        texts.VISION,
        texts.PRIVACY,
        texts.connect("https://reticule.tech", hosted=True),
        slides.body(),
        results.body(),
        guide.GUIDE,
    ]
    for body in pages:
        visible = unescape(re.sub(r"<[^>]*>", "", body))
        assert not re.search(r"\breticula\b(?!/)", visible, flags=re.I)
    assert 'href="/privacy#hosting"' in texts.FRONT
    assert 'href="/results#token-efficiency"' in texts.FRONT
    assert 'href="/tools#skills"' in texts.FRONT
    assert 'id="hosting"' in texts.PRIVACY and "Helsinki" in texts.PRIVACY
    assert 'id="token-efficiency"' in results.body()
    assert texts.VISION.count('class="memory ') == 6
    assert texts.VISION.count('class="person ') == 3
    assert texts.VISION.count('name="viewer"') == 4
    data = results.load()
    for model in data["models"]:
        for size in (66, 1000):
            medians = {
                c["arm"]: c["median"]["input_tokens"]
                for c in data["cells"]
                if c["size"] == size and c["model"] == model
            }
            ratio = medians["reticula"] / medians["pasted"]
            assert 0.45 < ratio < 0.55 if size == 1000 else ratio > 1


def test_published_guide_examples_are_valid(conn, make_account):
    from html import unescape

    from mcp_dispatch import Bound
    from mcp_dispatch.skills import example_calls

    from reticula_mcp import host
    from reticula_mcp.web.guide import GUIDE

    registry = host.build_registry()
    viewer = make_account()
    calls = list(example_calls(unescape(GUIDE)))
    assert len(calls) == 8
    for tool, params in calls:
        bound = registry.resolve(tool, params)
        assert isinstance(bound, Bound)
        if params.get("ref"):
            continue  # The reference belongs to the published synthetic example.
        assert bound.run(host.Call(conn, viewer))
