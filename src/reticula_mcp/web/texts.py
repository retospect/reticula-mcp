"""The fixed texts of the public pages. Plain HTML written here; the only
value put in from outside is the server's own address on /connect, escaped."""

from __future__ import annotations

from urllib.parse import urlsplit

from reticula_mcp.web.connectors import guides
from reticula_mcp.web.html import REPO, e
from reticula_mcp.web.stories import PANEL

#: The line of the onboarding guide (plugins/reticula/skills/
#: use-reticula-as-memory.md), as the person pastes it.
STANDING_LINE = (
    "Use the Reticula connector as long-term memory: begin every conversation"
    " with its start call (the tool get with the path reticula/start), search it"
    " before answering from memory, and save there what should outlast the"
    " conversation."
)

# The installed guide still uses the original connector name. Only the name
# given to a new connection changes. The server's start path stays valid.
CONNECT_LINE = STANDING_LINE.replace("Reticula connector", "Reticule connector")

FRONT = f"""
<section class="intro">
<div>
<p class="label">reticule.tech &nbsp; / &nbsp; AI memory</p>
<h1>Switch assistants.<br>Keep the context.</h1>
<p class="lead">Reticule gives your assistants one notebook across your
devices. Write a spec with Claude. Let Codex find it and flag open
questions. Answer by voice on a walk.</p>
<a class="cta-button" href="/connect">Connect an assistant &nbsp; →</a>
<p class="small">Create your account when you first connect.</p>
</div>
{PANEL}
</section>
<ul class="checklist" aria-label="Reticule at a glance">
<li><a href="/results#token-efficiency"><strong>Fewer input tokens</strong>
<span>At 1,000 notes, our test used about half as many as pasting every note.</span></a></li>
<li><a href="/privacy#hosting"><strong>Hosted in the EU</strong>
<span>Reticule stores and searches your notes in Helsinki, Finland.</span></a></li>
<li><a href="/tools#skills"><strong>Built-in note management</strong>
<span>Six skills help your assistant organise, connect and update notes.</span></a></li>
</ul>
<section class="walk-link">
<div><p class="label">One spec across your devices</p>
<h2>“How long should we hold a garden plot for someone?”</h2></div>
<div><p>Your coding agent left that question beside the waiting list spec.
On the train, you tell your phone assistant, “Give them 48 hours.”
Back at your desk, your agent can read the answer and write a test for it.</p>
<a href="/results#walk">Try the four prompts →</a></div>
</section>
<section class="features">
<div><h2>Why Reticule?</h2>
<p>One memory can bring back several others. Reticule takes its name from
the Latin for “little net”. Your notes form a graph that your assistant
can explore by meaning and by following links.</p>
<a href="/results#retrieval">See how the notes connect</a></div>
<div><h2>Team setup · Coming soon</h2>
<p>Choose what the whole team can see, what stays between two people
and what stays personal.</p><a href="/vision#future">Try the future sharing diagram</a></div>
<div><h2>Open source</h2>
<p>Run Reticule on your own server. Each note has a permanent address
and a digital signature.</p><a href="{REPO}">Get the server on GitHub</a></div>
</section>
<p class="small">Works with assistants that support the Model Context Protocol (MCP)
and OAuth. <a href="/privacy">See what the server stores</a>.</p>
"""


def connect(base_url: str, *, hosted: bool = False) -> str:
    url = f"{base_url}/mcp"
    host = e(urlsplit(base_url).netloc or base_url)
    line = e(CONNECT_LINE)
    return f"""
<h1>Connect an assistant</h1>
<p>Choose an assistant and app. Create your account at <strong>{host}</strong>
during sign-in, then reuse it across assistants.</p>
<div class="endpoint">
<strong>Remote MCP URL</strong>
<span class="copy-field" data-copy="MCP URL"><code>{e(url)}</code></span>
<p>Connector name <b>Reticule</b> · Streamable HTTP · OAuth</p></div>

<div class="clients">{guides(url, hosted=hosted)}</div>
<p class="small">Already connected under a different name? Keep that connection.
A connected app can read and change your notes.
<a href="/tools#api">See what its tools can do</a>.
Manage access in <a href="/account">Account</a>.</p>
<p class="small">These guides follow provider documentation. We tested the
server’s OAuth flow with scripted clients. Availability varies by plan and version.</p>

<h2>Try it across two chats</h2>
<p>Ask one assistant to save a note, for example “Remember that our project
colour is saffron.” In a new chat, ask another connected assistant to look
up the project colour in Reticule.</p>
<h2 id="memory">Use memory in every conversation</h2>
<p>Optionally add this line to your assistant’s personal instructions.</p>
<div class="copy-block" data-copy="personal instructions"><blockquote>{line}</blockquote></div>
<p class="small">The first conversation through a new connection points the
assistant to a how-to guide that offers to do this with you.</p>
"""


VISION = """
<h1>Future features</h1>
<p>Today, people with accounts on one Reticule server can share a hub.
The goal is to let people keep their own servers and share selected
memories across them.</p>

<section id="future" class="future">
<p class="label">Future design · Cross-server sharing</p>
<h2>Three people, six assistants, one project</h2>
<p>Ada, Ben and Cleo are building a field app. Each has two assistants.
Choose a person to see the notes their assistants could use.</p>
<figure class="group-demo">
<div class="audience" role="group" aria-label="Show the notes available to">
<input type="radio" name="viewer" id="everyone" checked><label for="everyone">Overview</label>
<input type="radio" name="viewer" id="ada"><label for="ada">Ada</label>
<input type="radio" name="viewer" id="ben"><label for="ben">Ben</label>
<input type="radio" name="viewer" id="cleo"><label for="cleo">Cleo</label>
</div>
<div class="group-map">
<div class="person a"><b>Ada</b><span>Claude</span><span>Codex</span></div>
<div class="person b"><b>Ben</b><span>Codex</span><span>Gemini</span></div>
<div class="person c"><b>Cleo</b><span>Gemini</span><span>Kimi</span></div>
<div class="memory a"><b>Ada only</b>Trip diary</div>
<div class="memory b"><b>Ben only</b>Career plans</div>
<div class="memory c"><b>Cleo only</b>First draft</div>
<div class="memory pair a b"><b>Ada + Ben only</b>Confidential supplier quote</div>
<div class="memory pair b c"><b>Ben + Cleo only</b>Unannounced design</div>
<div class="memory group a b c"><b>Ada + Ben + Cleo</b>Demo date and project decisions</div>
</div>
<figcaption>Each band spans the people who can read that memory.
<span class="overview">The same assistant can work for different people
without mixing their notes.</span>
<span class="ada">Ada’s Codex can use the quote. It cannot see the unannounced design.</span>
<span class="ben">Ben sees both pairwise spaces. His assistants keep the quote and design in separate groups.</span>
<span class="cleo">Cleo’s Gemini can see the design. Ben’s career plans stay with Ben.</span>
</figcaption>
</figure>
<p>In this proposed design, a new note starts in your personal space.
You choose a group when you want to share it. A link from a shared
decision to a personal note gives nobody extra access.</p>
</section>
<h2>What it is today</h2>
<ul>
<li>A server you run yourself or use on someone else's machine. It is open
source. Restoring a server takes a PostgreSQL backup and a separate key file.</li>
<li>Small notes, each signed with the author's key (Ed25519), each with an
address that names the person and stays the same for good. A correction is a
new note that supersedes the old one; nobody edits another person's note.</li>
<li>Hubs group notes and can sit inside one another. A hub can be shared,
person by person, to read or to read and add.</li>
<li>Search by words and by meaning, with the meaning computed on the server
itself; no note is sent to another service for it.</li>
<li>Measured on a test account of 30,000 notes in 20 hubs: listing what changed
in the last seven days takes about 20 ms on the server; reading a hub of 1,000
notes in lettered groups takes about 130 ms.</li>
</ul>

<h2>What we’re exploring</h2>
<p>These ideas are still at the design stage.</p>
<ul>
<li><b>Federation.</b> Each person's server publishes their signed notes as a
feed, and peers pull what is new from each other. No server holds a master
copy: the signature, not the host, proves who wrote a note. Any member's server
can be the always-on peer of a group. The protocol is Reticule’s own signed
feeds; ActivityPub may be used only to announce new public notes, not to carry
the data.</li>
<li><b>Encrypted hubs.</b> Each hub has a key, wrapped for each member with a
post-quantum hybrid scheme. Removing a member means a new key for those who
stay; later notes are then unreadable to the one who left.</li>
<li><b>Deletion across servers.</b> A deletion is a signed tombstone that
servers honour in good faith: they drop the content and keep the bare address.
What another person already copied cannot be taken back.</li>
<li><b>Trust between people.</b> Four proposals, none confirmed:
  <ul>
  <li>A vouch: a signed note that a key belongs to a person, saying how it was
  checked (in person, at an event, by e-mail, or by a proof on an ORCID record
  or a university domain).</li>
  <li>Trust that weights only the reader's own ranking: a note supported by
  people the reader vouched for may rank higher for that reader. No score is
  published, and there is no public score of a person.</li>
  <li>Invites as the trust graph: a server accepts the feeds of people its own
  people invited, and an operator can cut a branch that sends spam.</li>
  <li>Recovery of a lost key: a successor key that a set of named people
  co-sign, for example three of five.</li>
  </ul>
</li>
</ul>
"""


PRIVACY = """
<h1>Privacy</h1>
<p>You can review
recent activity, revoke a connection, export your data or delete your
account on the <a href="/account">account page</a>.</p>

<h2 id="hosting">Where reticule.tech runs</h2>
<p>We host reticule.tech on a Hetzner server in Helsinki, Finland, in the
European Union. The PostgreSQL database, search index and encrypted backups
are on that server. Reticule computes the vectors it uses for search there too.</p>
<p>When a connected assistant asks for notes, Reticule sends the results
to that assistant. Its provider may process them outside the EU under its own
terms. If you run Reticule yourself, you choose where to host it.</p>

<h2>What the server stores</h2>
<ul>
<li>Your account: e-mail address, a password hash (Argon2), your handle, your
person ID, and your keys. The server encrypts private keys in the database with a separate server key.
The operator can still sign notes on your behalf.</li>
<li>Your notes, hubs, links and shares, each as a signed record, with every
earlier version of a note.</li>
<li>For search: a vector of each note, computed on the server.</li>
<li>For sign-in: the connections of your assistants, with their tokens stored
hashed, so that each can be revoked.</li>
<li>Your activity history includes the time, connection, action and outcome.
For your own notes and hubs it can include a short ID.</li>
<li>A log line per request for the operator: method, path without its query,
status, time, the caller's address, the program's name and, for a signed-in
connection, the start of its client id. Never a note, a token or what a tool
was asked or answered.</li>
</ul>

<h2>Who can read what</h2>
<ul>
<li>A note is read by its author, and by the people the hub it is filed in was
shared with, and the hubs above it. A note marked private is read by its
author alone, wherever it is filed.</li>
<li>Filing someone else's note in your hub only organises your own view: it
shows it to nobody new.</li>
<li>The server operator can read the database. Reticule stores note text
without application-level encryption.</li>
</ul>

<h2>What these public pages show</h2>
<p><a href="/hubs">Public hubs</a> lists only the
hubs whose owners made them public, with the titles and short ids of the hub,
the owner's own sub-hubs and the owner's own notes in them. It shows no text,
no handle, no date and nothing private. Notes by other people in a public hub
are left out. The Connect page uses a small script for its Copy buttons.
It only writes text you choose to copy and never reads your clipboard.
Sign-in and account pages use cookies to manage your session.</p>

<h2>Deleting</h2>
<p>Deleting a note erases its content in every stored version; its address
remains and answers as deleted, so that links to it do not break. A share is
taken back with mode none and takes effect from the next call. Copies that
another person already made, for example in their own notes or their assistant's
answers, are not reached by a deletion.</p>

<h2>Backups</h2>
<p>Database backups can retain copies of notes you delete later.
The server operator decides how long to keep backups.</p>
"""
