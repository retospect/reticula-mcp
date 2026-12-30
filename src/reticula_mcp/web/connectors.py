"""Client-specific setup guides for /connect. Only Copy needs JS."""

from __future__ import annotations

import json

from reticula_mcp.web.html import e

_CLAUDE = "https://support.claude.com/en/articles/11176164"
_CHATGPT = "https://help.openai.com/en/articles/12584461"
_CODEX = "https://developers.openai.com/codex/mcp/"
_KIMI = "https://www.kimi.com/code/docs/en/"
_ANTIGRAVITY = "https://antigravity.google/docs/mcp/"
_PERPLEXITY = "https://www.perplexity.ai/help-center/en/articles/13915507-adding-custom-remote-connectors"


def _picker(group: str, title: str, choices: list[tuple[str, str]]) -> str:
    """Native radio groups give each provider its own remembered selection."""
    parts = [f'<div class="picker" role="group" aria-label="{e(title)}">']
    for i, (label, body) in enumerate(choices):
        key = f"{group}-{i}"
        parts.append(
            f'<input type="radio" name="{group}" id="{key}"'
            f' aria-controls="{key}-panel"{" checked" if not i else ""}>'
            f'<label for="{key}" id="{key}-name">{e(label)}</label>'
            f'<div class="pane" id="{key}-panel" aria-labelledby="{key}-name"'
            f' role="group">{body}</div>'
        )
    return "".join(parts) + "</div>"


def _guide(title: str, note: str, steps: str, docs: str) -> str:
    return f"""
<h2>{e(title)}</h2>
<p class="sharing">{note}</p>
{steps}
<p class="small"><a href="{e(docs)}">Provider guide ↗</a></p>"""


def _agent(name: str, note: str, setup: str, manual: str, docs: str) -> str:
    prompt = (
        f"Connect {name} to Reticule. Reuse a connection to this URL under any name. "
        "If reticule points elsewhere, stop and ask me. Preserve other settings. "
        f"{setup} Let me sign in privately. Never request credentials in chat. "
        "Verify access with the server’s documented start call. Report success or "
        "the next step without printing my notes or changing them."
    )
    return _guide(
        name,
        note,
        f"""<h3>Copy this prompt into {e(name)}</h3>
<div class="copy-block" data-copy="{e(name)} prompt">
<pre class="snip"><code>{e(prompt)}</code></pre></div>
<details><summary>Set up manually</summary>{manual}</details>""",
        docs,
    )


def _config(url: str, field: str = "url") -> str:
    config = {"mcpServers": {"reticule": {field: url}}}
    return _block(json.dumps(config, indent=2), "MCP configuration")


def _block(text: str, label: str = "setup command") -> str:
    return (
        f'<div class="copy-block" data-copy="{e(label)}">'
        f"<pre><code>{e(text)}</code></pre></div>"
    )


def _claude(url: str) -> str:
    web = _guide(
        "Claude.ai or Claude Desktop",
        "Connect once in either place. The same remote connector is available "
        "in Cowork and on your phone when you use the same Claude account.",
        """<ol>
<li>Open <strong>Customize → Connectors → Add custom connector</strong>.
In managed workspaces, an owner may need to add it first.</li>
<li>Enter <strong>Reticule</strong> and paste the MCP URL above.</li>
<li>Choose <strong>Sign in now</strong> and <strong>Register automatically</strong>.
Add the connector, sign in to Reticule and enable it in your chat.</li>
</ol>
<p class="small">If you choose “Use your own OAuth client”, enter this client ID
and leave the secret blank.</p>
<span class="copy-field" data-copy="Claude client ID"><code>reticule-claude</code></span>""",
        _CLAUDE,
    )
    mobile = _guide(
        "Claude on iOS and Android",
        "Already connected on Claude.ai or Desktop? Sign in to the same Claude "
        "account and look for Reticule in your chat’s connectors.",
        """<p>For a first connection, check <strong>Settings → Connectors</strong>.
If you see <strong>Add custom connector</strong>, enter Reticule and the MCP URL,
choose automatic registration and sign in. Mobile setup is in beta. If the
option is missing, use the Web &amp; desktop steps and reopen the app.</p>""",
        _CLAUDE,
    )
    code = _agent(
        "Claude Code",
        "With a Claude.ai subscription login, check <code>/mcp</code> for your "
        "Claude.ai connector first. With an API key or another provider, add it locally.",
        f"If missing, run claude mcp add --transport http reticule {url} "
        "for this project. Guide me through /mcp if sign-in is needed.",
        f"""<p>Only if Reticule is missing, run this in the project directory.</p>
{_block(f"claude mcp add --transport http reticule {url}")}
<p>Open <code>/mcp</code>, choose reticule and authenticate.</p>""",
        "https://code.claude.com/docs/en/mcp",
    )
    return _picker(
        "claude",
        "Claude client",
        [("Web & desktop", web), ("Mobile app", mobile), ("Claude Code", code)],
    )


def _openai(url: str, hosted: bool) -> str:
    shared = (
        "ChatGPT desktop, Codex CLI and the Codex IDE extension share MCP "
        "settings on the same Codex host. Check the server list before adding it."
    )
    choices = []
    if hosted:
        web = _guide(
            "ChatGPT on the web",
            "Web setup is separate from local Codex settings. Your plan and "
            "workspace determine who can create a custom connection and save notes.",
            """<ol>
<li>Open <strong>Plugins → + → Add custom MCP server</strong>. If this option
is missing, check with your workspace administrator.</li>
<li>Name it <strong>Reticule</strong>. Paste the MCP URL and choose OAuth
with dynamic registration.</li>
<li>Review the permissions, create the plugin and sign in to Reticule.
Select it in a chat. Check that writes are enabled before asking it to save notes.</li>
</ol>""",
            _CHATGPT,
        )
        choices.append(("ChatGPT web", web))
    desktop = _guide(
        "ChatGPT desktop",
        shared,
        """<ol>
<li>Open <strong>Settings → MCP servers</strong>. If Reticule is already
there, select it. Otherwise choose <strong>Add server</strong>.</li>
<li>Enter reticule, select <strong>Streamable HTTP</strong>, paste the MCP URL,
save and restart the server.</li>
<li>Select <strong>Authenticate</strong> if prompted. Check <code>/mcp</code>
in the composer.</li></ol>""",
        _CODEX,
    )
    codex = _agent(
        "Codex CLI or IDE",
        shared,
        f"If missing, run codex mcp add reticule --url {url}. "
        "Run codex mcp login reticule only if needed.",
        f"""{_block(f"codex mcp add reticule --url {url}")}
<p>If you still need to sign in, run this command.</p>
{_block("codex mcp login reticule", "Codex login command")}
<p>Check the connection with <code>codex mcp list</code>.</p>""",
        _CODEX,
    )
    choices.extend([("Desktop app", desktop), ("Codex CLI & IDE", codex)])
    if hosted:
        mobile = _guide(
            "ChatGPT on mobile",
            "OpenAI lists custom MCP connection setup as web-only.",
            """<p>Use <strong>ChatGPT web</strong> to add Reticule. Check your
mobile chat’s tools before relying on it there. A local Codex connection
doesn’t install a plugin on your phone.</p>""",
            _CHATGPT,
        )
        choices.append(("Mobile app", mobile))
    return _picker("openai", "OpenAI client", choices)


def _kimi(url: str) -> str:
    shared = (
        "Kimi Code Desktop, the CLI and its local web interface use the same "
        "MCP settings for the same home directory and project."
    )
    setup = (
        "Check .kimi-code/mcp.json in this project for overrides. If missing, "
        "merge reticule into mcpServers in ~/.kimi-code/mcp.json "
        f"(use $KIMI_CODE_HOME/mcp.json if set) with url set to {url}. "
    )
    manual = f"""<p>Merge this entry into <code>~/.kimi-code/mcp.json</code>
or <code>$KIMI_CODE_HOME/mcp.json</code> if set. Keep existing servers.
Check <code>.kimi-code/mcp.json</code> in your project for overrides.</p>
{_config(url)}"""
    cli = _agent(
        "Kimi Code CLI",
        shared + " Run slash commands inside Kimi Code.",
        setup + "Guide me through /mcp-config login reticule inside Kimi Code.",
        """<p>Open <code>/mcp-config</code> in Kimi Code to add the HTTP server,
or edit the file directly.</p>"""
        + manual
        + """<p>In Kimi Code, run <code>/mcp-config login reticule</code>.
Complete sign-in in your browser and start a fresh session.</p>""",
        _KIMI + "kimi-code-cli/customization/mcp.html",
    )
    desktop = _agent(
        "Kimi Code Desktop",
        shared,
        setup + "Tell me when to open a new session and approve sign-in.",
        manual
        + """<p>Start a new session. Approve the authentication request
in Kimi and finish signing in through your browser.</p>""",
        _KIMI + "kimi-code-desktop/settings-and-extensions.html",
    )
    web = _guide(
        "Kimi Code in a browser",
        shared,
        """<p>Use the <strong>Code CLI</strong> steps once, then start
<code>kimi web</code> on that computer. If asked, approve the request and
choose <strong>Open authorization page</strong> to finish signing in.</p>
<p>This guide covers the web interface served by Kimi Code. We haven’t
verified a connection from the hosted Kimi chat.</p>""",
        _KIMI + "kimi-code-cli/guides/web.html",
    )
    editor = _guide(
        "Kimi Code for VS Code",
        "Check the extension’s own MCP list before adding a second entry.",
        """<ol>
<li>Open the gear menu in Kimi Code and choose <strong>MCP Servers</strong>.</li>
<li>If needed, add reticule as an HTTP server with the MCP URL above.</li>
<li>Select OAuth, authorize in your browser and test the connection before saving.</li>
</ol>""",
        _KIMI + "kimi-code-for-vscode/customization.html",
    )
    return _picker(
        "kimi",
        "Kimi client",
        [
            ("Code CLI", cli),
            ("Desktop app", desktop),
            ("Local web", web),
            ("VS Code", editor),
        ],
    )


def _google(url: str, hosted: bool) -> str:
    choices = []
    if hosted:
        shared = (
            "Antigravity CLI and IDE read the same global file on this computer. "
            "In the app, compare its config path before adding a copy. "
            "Gemini CLI uses separate settings."
        )
        editor = _agent(
            "Antigravity",
            shared,
            "Check the active mcp_config.json and any workspace override. "
            "If Reticule is missing, merge reticule under mcpServers in the active user "
            f"config with serverUrl set to {url}. Guide me to Authenticate.",
            f"""<p><strong>IDE</strong> — In the agent panel, open … → MCP Servers →
Manage MCP Servers → View raw config.</p>
<p><strong>App</strong> — Open Customizations → Installed → MCP Servers →
Copy Config File Path. Open that file.</p>
<p>Merge this entry into <code>mcp_config.json</code>, keeping existing servers.</p>
{_config(url, "serverUrl")}
<p>Restart the server and choose <strong>Authenticate</strong>. If given a
code, paste it only into Antigravity’s authorization field.</p>""",
            _ANTIGRAVITY,
        )
        cli = _agent(
            "Antigravity CLI",
            shared,
            f"If missing, run agy mcp add --type http reticule {url}. "
            "Guide me to /mcp and Authenticate.",
            f"""{_block(f"agy mcp add --type http reticule {url}")}
<p>In Antigravity, open <code>/mcp</code>, choose reticule and select
<strong>Authenticate</strong>. Enter any returned code only in the
authorization field.</p>""",
            _ANTIGRAVITY,
        )
        choices.extend([("Antigravity app & IDE", editor), ("Antigravity CLI", cli)])
    gemini = _agent(
        "Gemini CLI",
        "This adds the server to the current project in Gemini CLI. The Gemini "
        "app and Antigravity each have their own setup.",
        f"If missing, run gemini mcp add --transport http reticule {url}. "
        "Guide me through /mcp auth reticule.",
        f"""{_block(f"gemini mcp add --transport http reticule {url}")}
<p>In Gemini CLI, run <code>/mcp auth reticule</code> to sign in.</p>""",
        "https://geminicli.com/docs/tools/mcp-server/",
    )
    choices.append(("Gemini CLI", gemini))
    if hosted:
        apps = _guide(
            "Gemini on the web and mobile",
            "Reticule sign-in isn’t verified for Gemini Apps yet. For a coding "
            "session, choose Gemini CLI or Antigravity above.",
            """<p>Google lets eligible personal accounts add custom apps in
<strong>Settings → Connected Apps</strong> on the web and use them on mobile.
We haven’t confirmed which address Google uses to return you to Gemini
after sign-in, so this connection may fail.</p>""",
            "https://support.google.com/gemini/answer/17209137",
        )
        choices.append(("Gemini web & app", apps))
    return _picker("google", "Google client", choices)


def _perplexity() -> str:
    fields = """<li>Enter Reticule and the MCP URL. Under <strong>Advanced</strong>,
choose OAuth and Streamable HTTP. Use automatic registration. If a client ID
is needed, enter the following and leave the secret empty.
<span class="copy-field" data-copy="Perplexity client ID"><code>reticule-perplexity</code></span></li>"""
    web = _guide(
        "Perplexity on the web",
        "Use this for your own notes. In an organization, your administrator "
        "may need to allow custom connectors.",
        f"""<ol><li>Open <strong>Plugins → Add custom → Add MCP connector</strong>
and select <strong>Remote</strong>.</li>{fields}
<li>Review the permissions and choose <strong>Add as plugin</strong> or
<strong>Add</strong>. Select Connect or open the connector card to sign in.</li></ol>""",
        _PERPLEXITY,
    )
    apps = _guide(
        "Perplexity on iOS, Android and Mac",
        "After web setup, check Installed on the same account. You may see "
        "both a plugin and a connector card for one connection.",
        """<p>Open Reticule and choose <strong>Connect</strong> if prompted.
If it’s missing, check your account and workspace, then use the
<strong>Web</strong> steps. Ask Perplexity to use Reticule by name.</p>""",
        _PERPLEXITY,
    )
    org = _guide(
        "Perplexity Enterprise",
        "Ask each member to sign in individually. Authorizing a whole organization "
        "with your personal login would give others access to your memory.",
        f"""<ol><li>As an administrator, open <strong>Organization settings →
Connectors → Custom connector</strong>.</li>{fields}
<li>Require individual authentication, add the connector, then turn it on
in Organization settings. Each person signs in to their own Reticule account.</li>
</ol>""",
        _PERPLEXITY,
    )
    return _picker(
        "perplexity",
        "Perplexity client",
        [("Web", web), ("Apps", apps), ("Enterprise", org)],
    )


def _others(url: str, hosted: bool) -> str:
    cursor = _agent(
        "Cursor",
        "Cursor’s editor and CLI can read the same project configuration. "
        "This prompt uses your current project.",
        "Check both project and user MCP settings. If missing, merge reticule "
        f"into mcpServers in .cursor/mcp.json with url set to {url}. "
        "Show me how to authorize it.",
        f"""<p>Merge this into <code>.cursor/mcp.json</code> in your project,
or <code>~/.cursor/mcp.json</code> for all projects. Keep existing entries.</p>
{_config(url)}
<p>Enable the server in Cursor’s MCP settings and follow the OAuth prompt.</p>""",
        "https://cursor.com/guides/coding-agent-mcp",
    )
    choices = [("Cursor", cursor)]
    if hosted:
        vscode = _guide(
            "VS Code with GitHub Copilot",
            "Copilot Global shares the configuration with compatible Copilot clients "
            "on this computer. Each client may still ask you to sign in.",
            """<ol>
<li>In the Command Palette, run <strong>MCP: Add Server</strong> and select HTTP.</li>
<li>Paste the URL, enter reticule and choose <strong>Global → Copilot Global</strong>
if you want it available across projects.</li>
<li>Open <strong>MCP: List Servers</strong>, start reticule and sign in when prompted.
Enable its tools in your chat.</li></ol>""",
            "https://code.visualstudio.com/docs/agent-customization/mcp-servers",
        )
        choices.append(("VS Code & Copilot", vscode))
    choices.append(
        (
            "Other MCP",
            """<h2>Another MCP client</h2>
<p class="sharing">Check whether it supports remote MCP over Streamable HTTP
and OAuth with automatic client registration.</p>
<p>Add reticule using the URL above. Use PKCE (S256) with no client secret.
Desktop clients can return to localhost. A hosted client needs a callback
approved by the operator. If a secret is mandatory, stop and check the
client’s public OAuth options.</p>""",
        )
    )
    return _picker("other", "Other clients", choices)


def guides(url: str, *, hosted: bool) -> str:
    providers = [
        ("Claude", _claude(url)),
        ("OpenAI", _openai(url, hosted)),
        ("Kimi", _kimi(url)),
        ("Google", _google(url, hosted)),
    ]
    if hosted:
        providers.append(("Perplexity", _perplexity()))
    providers.append(("Other tools", _others(url, hosted)))
    return _picker("provider", "Assistant provider", providers)
