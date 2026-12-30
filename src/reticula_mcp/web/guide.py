"""Public guide to the existing memory skills and their MCP tools."""

from __future__ import annotations

from reticula_mcp.calls import call, guide
from reticula_mcp.web.examples import GARDEN_QUESTION, PRUNING
from reticula_mcp.web.html import e


def _example(*calls: str) -> str:
    return "<pre><code>" + e("\n".join(calls)) + "</code></pre>"


_QUERY = "trimming the hedge by the gate"


GUIDE = f"""
<p class="label">Reticule &nbsp; / &nbsp; Skills &amp; tools</p>
<h1>How your assistant remembers</h1>
<p class="lead">Ask a question in your own words. Your assistant can find
the original decision, follow the evidence and keep the answer up to date.</p>
<p><a href="#skills">Note management</a> · <a href="#search">Search API</a> ·
<a href="#api">All five MCP tools</a></p>

<section class="handoff">
<p class="label">Example · From a garden notebook</p>
<h2>“{GARDEN_QUESTION}”</h2>
<p>Last summer, one assistant saved your garden plan and linked each plant
to its care notes. Months later, you ask a different assistant this question.</p>
<blockquote>That hedge is common lilac. Its spring flower buds were already
on the branches in February. Trimming then would have cut off many of them,
so we decided to wait until the flowers faded.</blockquote>
<p>You never mentioned lilacs or flower buds. The garden plan identifies
the hedge, and the linked notes explain the timing.</p>
<p class="small"><a href="/results#retrieval">See the linked garden notes</a>
· <a href="/results#lookup-example">Compare a measured search with all the notes</a></p>
</section>
<p>Connect both assistants to one account and add the
<a href="/connect#memory">standing instruction</a> if you want them to check
memory at the beginning of each conversation. Each assistant decides when
to use its tools. For an important decision, ask it to show the source.</p>

<section class="skill-guide" id="skills">
<h2>Six built-in skills</h2>
<p>A skill is a short guide your assistant can look up when it needs to
perform a task. Try one of these requests in a connected chat.</p>
<details open><summary>Organise a project notebook</summary>
<blockquote>Group the garden decisions together. Show me which notes
say the same thing before combining them.</blockquote>
<p>A <strong>hub</strong> groups related notes. The assistant can file
a note in more than one hub, nest hubs or write a summary that replaces
several older notes. Earlier versions remain available.</p></details>
<details><summary>Tag notes and link the evidence</summary>
<blockquote>Tag this as a decision and link it to the note about lilac buds.</blockquote>
<p>Tags such as <code>decision</code> work across projects. A named link can
show that one note explains, supports or disputes another.</p></details>
<details><summary>Make memory a habit</summary>
<blockquote>Help me set up Reticule for future conversations.</blockquote>
<p>The assistant can suggest a standing instruction for your app. It tells
the assistant to check existing notes before answering or writing, and to
save useful decisions for next time.</p></details>
<details><summary>Find someone on this server</summary>
<blockquote>Find Ada in the directory. Check the handle with me first.</blockquote>
<p>The assistant can look up listed people and help you decide whether to
list your own account. Finding a handle gives that person no access.</p></details>
<details><summary>Review and share a hub</summary>
<blockquote>Who can read the garden hub? Give Ada read access only.</blockquote>
<p>The assistant can check access and, when asked, grant, change or remove
it for someone on the same server. Read access covers the hub and its
sub-hubs. See the <a href="/vision#future">future design for groups across servers</a>.</p></details>
<details><summary>Report a problem</summary>
<blockquote>Show me a short report of what failed. Remove personal data
and secrets before sending it to the operator.</blockquote>
<p>This guide covers retrying a failed call and recording a brief debug
note that the server operator can read.</p></details>
</section>

<section id="search" class="api-guide">
<p class="label">For builders</p>
<h2>Search API</h2>
<p>Reticule exposes <code>search</code> as an MCP tool. The assistant sends
a JSON object and gets short matches it has permission to read. It can then
use <code>get</code> to read just the notes it needs.</p>
<h3>Find a decision</h3>
{_example(call("search", q=_QUERY, t="note", limit=3))}
<p>Reticule combines keyword matches with similarity in meaning. A result
includes a short ID the assistant can use to request the full note.</p>
<h3>Catch up after a week away</h3>
{_example(call("search", q="", since="7d", limit=5))}
<p>An empty query with <code>since</code> lists recent changes. Add a
<code>hub</code> ID to focus on one project and its sub-hubs.</p>
<h3>Find and read a skill</h3>
{_example(call("search", q="how do I move a note", t="skill"), guide("organise-notes"))}
<details><summary>All search arguments</summary>
<dl>
<dt>q</dt><dd>Query text. Use an empty string for a listing.</dd>
<dt>t</dt><dd>One kind, such as note, hub, paper, person or skill.</dd>
<dt>hub</dt><dd>Restrict a note search to a hub and its descendants.</dd>
<dt>limit</dt><dd>Maximum matches. Note search defaults to 10 and caps at 50.</dd>
<dt>since</dt><dd>Changes since a date or a duration such as 36h or 7d.</dd>
<dt>include_superseded</dt><dd>Set to true to include notes replaced by newer ones.</dd>
</dl></details></section>
<section class="api-guide" id="api">
<h2>Five MCP tools</h2>
<p>One connection gives your assistant five tools through
<code>mcp-dispatch</code>. The examples below show the tool name followed
by its arguments. The published paths keep their original spelling for
compatibility.</p>
<dl>
<dt>get</dt><dd>Start a conversation, read a note, follow links, check access
or open a guide.</dd>
<dt>search</dt><dd>Find matching notes, recent changes, hubs, people or skills.</dd>
<dt>create</dt><dd>Save a note, update it with a new version, add a tag
or link two notes.</dd>
<dt>share</dt><dd>Grant or revoke access to a hub on your request.</dd>
<dt>destroy</dt><dd>Erase a specific note on your request. Erasure is permanent.</dd>
</dl>
<details><summary>Example calls for a connected client</summary>
<p>Start a session, look for an existing decision, then read the result.
Replace the example ID with the one returned by search.</p>
{_example(call("start"), call("search", q=_QUERY, t="note"), call("get", ref="38baf3ee", hops=1))}
<p>If you want to save a new decision, the following call writes a note.</p>
{_example(call("put", text=PRUNING, tags=["decision"]))}
</details>
<p><a href="/connect">Connect an assistant</a> ·
<a href="/results#retrieval">How retrieval works</a> ·
<a href="/privacy#hosting">Where your notes live</a></p>
</section>
"""
