"""/results, "How well it works": rendered only from web/results.json, which
RETICULA4 writes from its benchmark (arms: Reticula, all notes pasted, no
memory; memory sizes; models).

Every number on the page is a value of the file, printed as it is there
(integers with thousands separators), or a right-answer share of the file as
a whole percent. The per-question bars share a scale within a model. Older data without
question detail uses the summary chart. With the stub (status "not measured yet") the page says so and shows
no number.
"""

from __future__ import annotations

import json
from importlib import resources
from typing import Any

from reticula_mcp.web.html import e

MEASURED = "measured"
# one colour and dash per arm, in the order of the file
_ARM_STYLE = (
    ("#2B7A78", ""),
    ("#A34E15", ' stroke-dasharray="10 6"'),
    ("#4A5568", ' stroke-dasharray="3 5"'),
)


def load(text: str | None = None) -> dict[str, Any]:
    if text is None:
        text = (resources.files("reticula_mcp.web") / "results.json").read_text(
            encoding="utf-8"
        )
    data = json.loads(text)
    return data if isinstance(data, dict) else {}


def _num(value: Any) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return f"{value:,}"
    return e(value)


def _percent(share: Any) -> str:
    """A right-answer share of the file (0 to 1) as a whole percent."""
    if isinstance(share, bool) or not isinstance(share, (int, float)):
        return ""
    return f"{round(share * 100)}%"


def _cell(
    data: dict[str, Any], arm: str, size: Any, model: str
) -> dict[str, Any] | None:
    for c in data.get("cells", []):
        if c.get("arm") == arm and c.get("size") == size and c.get("model") == model:
            return c
    return None


def _tokens(cell: dict[str, Any]) -> list[Any] | None:
    median = cell.get("median") or {}
    if "input_tokens" not in median or "output_tokens" not in median:
        return None
    return [median["input_tokens"], median["output_tokens"]]


def _chart(data: dict[str, Any], model: str) -> str:
    """Tokens per question by memory size, one line per arm, for one model.
    The height of a point is input + output tokens; its label says both."""
    sizes = data.get("sizes", [])
    arms = data.get("arms", [])
    width, height, left, top, bottom = 900, 420, 60, 30, 70
    if not sizes:
        return ""
    step = (width - left - 40) / max(len(sizes) - 1, 1)
    totals = []
    for arm in arms:
        for size in sizes:
            c = _cell(data, arm["id"], size, model)
            t = _tokens(c) if c and c.get("fits", True) else None
            if t:
                totals.append(t[0] + t[1])
    top_total = max(totals) if totals else 1
    parts = [
        f'<line x1="{left}" y1="{height - bottom}" x2="{width - 20}"'
        f' y2="{height - bottom}" stroke="#C9C4B6" stroke-width="2"/>'
    ]
    for i, size in enumerate(sizes):
        x = left + i * step
        parts.append(
            f'<text x="{x}" y="{height - bottom + 30}" text-anchor="middle"'
            f' font-size="18" fill="#4A5568">{_num(size)} notes</text>'
        )
    legend_y = height - 14
    for n, arm in enumerate(arms):
        colour, dash = _ARM_STYLE[n % len(_ARM_STYLE)]
        for i, size in enumerate(sizes):
            x = left + i * step
            c = _cell(data, arm["id"], size, model)
            if c is not None and c.get("fits") is False:
                parts.append(
                    f'<text x="{x}" y="{top + 20 + n * 24}" text-anchor="middle"'
                    f' font-size="16" fill="{colour}">does not fit</text>'
                )
                continue
            t = _tokens(c) if c else None
            if not t:
                continue
            y = (height - bottom) - (t[0] + t[1]) / top_total * (
                height - bottom - top - 40
            )
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{colour}"/>')
            parts.append(
                f'<text x="{x + 8:.1f}" y="{y - 8:.1f}" font-size="15" fill="{colour}">'
                f"{_num(t[0])} in, {_num(t[1])} out</text>"
            )
        lx = left + n * 280
        parts.append(
            f'<line x1="{lx}" y1="{legend_y - 6}" x2="{lx + 30}" y2="{legend_y - 6}"'
            f' stroke="{colour}" stroke-width="3"{dash}/>'
            f'<text x="{lx + 38}" y="{legend_y}" font-size="16" fill="#13212E">'
            f"{e(arm.get('label', arm['id']))}</text>"
        )
    title = f"Tokens per question by memory size, {model}"
    return (
        f'<svg class="diagram" viewBox="0 0 {width} {height}" role="img"'
        f' aria-label="{e(title)}" font-family="Arial, sans-serif">'
        f"<title>{e(title)}</title>{''.join(parts)}</svg>"
    )


def _table(data: dict[str, Any]) -> str:
    """Right-answer share per arm and model, a column per memory size."""
    sizes = data.get("sizes", [])
    head = "".join(f"<th>{_num(s)} notes</th>" for s in sizes)
    rows = []
    for model in data.get("models", []):
        for arm in data.get("arms", []):
            cells = []
            for size in sizes:
                c = _cell(data, arm["id"], size, model)
                if c is None:
                    cells.append("<td>not run</td>")
                elif c.get("fits") is False:
                    cells.append("<td>does not fit</td>")
                else:
                    cells.append(
                        f"<td>{_percent(c.get('right_share'))}"
                        f' <span class="small">({_num(c.get("runs", ""))} runs)</span></td>'
                    )
            rows.append(
                f"<tr><th>{e(model)}</th><th>{e(arm.get('label', arm['id']))}</th>"
                f"{''.join(cells)}</tr>"
            )
    return (
        '<table class="results"><thead><tr><th>Model</th><th>Memory</th>'
        f"{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )


BACKGROUND = """
<h1>How well it works</h1>
<p class="lead">What happens when the answer you need is buried in a project
you last worked on months ago?</p>
<p><a href="#walk">Try a coding handoff</a> ·
<a href="#benchmark">See the benchmark</a> ·
<a href="/benchmark.json">Download the data</a></p>

<h2 id="retrieval">How Reticule finds a memory</h2>
<p>A <strong>graph</strong> is a collection of things and the connections
between them. Here the things are notes. A project folder called a
<strong>hub</strong> groups them. A note can belong to several hubs, and
a link can say that one decision explains or replaces another.</p>
<figure class="note-graph" aria-label="Example of two linked notes">
<div><small>Field app · Requirement</small>Surveyors lose signal in the hills.</div>
<span>explains</span>
<div><small>Field app · Decision</small>Save drafts locally until the phone reconnects.</div>
</figure>
<p>Ask “Why keep a copy on the phone?” and your assistant can search by
keywords and by meaning. It can follow the decision’s link to the original
field report. Reticule checks which notes the account may read.</p>
<p><strong>Retrieval-augmented generation (RAG)</strong> means the assistant
looks up relevant material and uses it to write an answer. Reticule handles
the lookup. Your assistant decides when to search and how to use the results.
It can miss a note, so ask it to show the source when the answer matters.
<a href="/tools#search">See the search tools your assistant uses</a>.</p>

<h2>How is that different from files?</h2>
<p>A project file such as <code>AGENTS.md</code> works well for instructions
that should travel with the code. Git lets you review changes alongside
the implementation. An assistant with file access can search a repository,
and a separate index can give files semantic search too.</p>
<p>Reticule keeps individual decisions and open questions available across
apps. Your phone assistant can read a project note without a checkout of
your repository. You can update the answer once and find it from another
connected app. Keep build rules in the repo and use the notebook for the
questions that follow you away from your desk.</p>

<section class="handoff" id="walk">
<p class="label">Try it · One account, two assistants</p>
<h2>Answer open issues on a walk</h2>
<p>Connect your coding assistant and phone to the same Reticule account.
Try these prompts on a project called Field app.</p>
<h3>Before you leave · Coding assistant</h3>
<blockquote>Keep a list of open issues in my Field app notes in Reticule.
For each decision you need from me, save the question, options and your
recommendation. Leave out code and secrets.</blockquote>
<h3>On the train or out walking · Phone</h3>
<blockquote>Read me the open Field app questions one at a time. Save each
answer with its question and mark it answered. Keep unanswered issues open.</blockquote>
<p>For example, “Should drafts expire?” You might answer, “Keep drafts
until the surveyor submits or discards them. Some trips last weeks.”</p>
<h3>Back at your desk · Coding assistant</h3>
<blockquote>Read my decisions in Reticule. Tell me what changed and which
issues are still open. Show me your plan before editing code.</blockquote>
<p>Each assistant checks the notebook when you ask. An answer on your phone
doesn’t automatically restart a coding session or change a GitHub issue.</p>
<a href="/connect">Connect your assistants →</a>
</section>
"""


def _lookup_example(data: dict[str, Any]) -> str:
    """The measured inputs for the first query at the smallest size."""
    if "example" not in data:
        return ""
    sample = data["example"]
    row = data["rows"][0]
    question, answer = data["questions"][0]
    notes = "\n".join(sample["notes"])

    def highlight(text: str) -> str:
        # Keep the text, including whitespace and identifiers, exactly as counted.
        return e(text).replace(e(answer), f"<mark>{e(answer)}</mark>", 1)

    size = _num(row["size"])
    tokens = _num(row["reply_tokens"][0])
    explanation = ""
    if sample["same_reply_at_all_sizes"]:
        explanation = f"""<p>All {len(data["rows"])} notebook sizes returned this exact
reply. Only one note matched. Its ID, the quoted text and the instructions
for fetching the note are all included in the {tokens} tokens.</p>"""
    return f"""
<section id="lookup-example">
<p class="label">What the assistant receives</p>
<h3>{e(question)}</h3>
<p>Scroll through the full notebook or read the search result.
The matching note is highlighted in both.</p>
<div class="measures">
<div><strong>All {size} notes · {_num(row["full_notes"])} tokens</strong>
<pre tabindex="0" role="region" aria-label="All {size} notes">{highlight(notes)}</pre></div>
<div><strong>Search reply · {tokens} tokens</strong>
<pre tabindex="0" role="region" aria-label="Exact search reply">{highlight(sample["reply"])}</pre></div>
</div>
<p><strong>Example answer</strong> “{e(answer)}”<sup><a href="#database-choice"
aria-label="Database footnote">*</a></sup></p>
{explanation}
<p class="small" id="database-choice">* SQLite is the choice in the fictional
field app. We chose PostgreSQL for Reticule.</p>
</section>
"""


def _retrieval(data: dict[str, Any]) -> str:
    """Compare only the text available for an answer, without model overhead."""
    rows = data["rows"]
    ceiling = max(row["full_notes"] for row in rows)
    chart = []
    for row in rows:
        counts = row["reply_tokens"]
        pasted = row["full_notes"]
        median = row["median_reply"]
        chart.append(
            f'<tr><th scope="row">{_num(row["size"])}</th>'
            f'<td><meter min="0" max="{ceiling}" value="{pasted}"></meter> {_num(pasted)}</td>'
            f'<td><meter min="0" max="{ceiling}" value="{median}"></meter> {_num(median)}</td>'
            f"<td>{_num(min(counts))}–{_num(max(counts))}</td>"
            f"<td>{sum(row['matches'])} / {len(counts)}</td></tr>"
        )
    footnote = (
        '<sup><a href="#database-choice" aria-label="Database footnote">*</a></sup>'
        if "example" in data
        else ""
    )
    questions = "".join(
        f"<li><strong>{e(q)}</strong> {e(answer)}{footnote if i == 0 else ''}<br>"
        + " · ".join(
            f"{_num(row['size'])} notes → {_num(row['reply_tokens'][i])} tokens"
            for row in rows
        )
        + "</li>"
        for i, (q, answer) in enumerate(data["questions"])
    )
    medians = {r["median_reply"] for r in rows}
    takeaway = (
        f"The median stayed at {_num(rows[0]['median_reply'])} tokens across these runs."
        if len(medians) == 1
        else f"Median reply length ranged from {_num(min(medians))} to {_num(max(medians))} tokens."
    )
    return f"""
<h2>How much text does a lookup return?</h2>
<p>This separate test uses Reticule’s real search on synthetic project notes.
We added more unrelated issues to the same notebook, then asked the same
questions at each size. Each search could return up to {data["limit"]} notes.
A hit means the expected note appeared in the reply.</p>
<div class="data-scroll" tabindex="0" role="region" aria-label="Search token counts">
<table class="results lookup"><thead><tr><th>Notes</th><th>Paste all</th>
<th>Median reply</th><th>Reply range</th><th>Hits</th></tr></thead>
<tbody>{"".join(chart)}</tbody></table></div>
{_lookup_example(data)}
<p>{takeaway} The range shows the shortest and longest reply at each size.
The extra notes follow a simple template and cover different topics.
A notebook with many similar decisions could be harder to search.</p>
<p class="small">These counts cover the full note text or the search reply,
including its identifiers and hints. They exclude the assistant’s instructions,
tool definitions, conversation and generated answer. The search model was
{e(data["model"])}. We counted tokens with {e(data["encoding"])}. These counts
are separate from Claude’s usage above.</p>
<details><summary>Inspect the lookup questions, target notes and counts</summary>
<ol>{questions}</ol>
<p>To repeat this test, download the <a href="/reticule-source.tar.gz">source</a>
and follow the steps in <code>scripts/benchmark-retrieval</code>.
New note IDs can change the counts slightly.</p></details>
"""


def _by_question(data: dict[str, Any], model: str) -> str:
    """Bars show measured input medians for each question at each tested size."""
    groups = [c for c in data["cells"] if c["model"] == model and c.get("per_question")]
    if not groups:
        return _chart(data, model)
    ceiling = max(
        row["median"]["input_tokens"] for c in groups for row in c["per_question"]
    )
    columns = []
    for size in data["sizes"]:
        cells = [c for c in groups if c["size"] == size]
        if not cells:
            continue
        rows = []
        for question in data["questions"]:
            bars = []
            for c in cells:
                point = next(p for p in c["per_question"] if p["id"] == question["id"])
                value = point["median"]["input_tokens"]
                bars.append(
                    f'<td><meter min="0" max="{ceiling}" value="{value}"></meter>'
                    f" {_num(value)}</td>"
                )
            rows.append(
                f'<tr><th scope="row">{e(question["id"].upper())}</th>{"".join(bars)}</tr>'
            )
        labels = {"reticula": "Reticule", "pasted": "Pasted", "none": "None"}
        names = "".join(f"<th>{labels[c['arm']]}</th>" for c in cells)
        summary = "".join(
            f"<td><b>{_num(c['median']['input_tokens'])}</b><br>{_num(c['median']['output_tokens'])}</td>"
            for c in cells
        )
        columns.append(
            f'<table class="results tokens"><caption>{_num(size)} notes</caption>'
            f"<thead><tr><th>Item</th>{names}</tr></thead><tbody>{''.join(rows)}</tbody>"
            f"<tfoot><tr><th>In<br>Out</th>{summary}</tr></tfoot></table>"
        )
    return '<div class="measures">' + "".join(columns) + "</div>"


def _takeaway(data: dict[str, Any]) -> str:
    """Summarise only the observed contrast, when both tested sizes support it."""
    pairs = []
    for size in data["sizes"]:
        for model in data["models"]:
            tool = _cell(data, "reticula", size, model)
            full = _cell(data, "pasted", size, model)
            if tool and full and tool.get("per_question") and full.get("per_question"):
                pairs.append((size, tool, full))
    if not pairs or not all(
        a["right_share"] == b["right_share"] == 1 for _, a, b in pairs
    ):
        return ""
    low, high = pairs[0][0], pairs[-1][0]
    if low == high or not all(
        (a["median"]["input_tokens"] > b["median"]["input_tokens"]) == (size == low)
        for size, a, b in pairs
        if size in (low, high)
    ):
        return ""
    runs = sum(c["runs"] for c in data["cells"])
    repeats = pairs[0][1]["per_question"][0]["runs"]
    comparisons = "".join(
        f"<li>{e(tool['model'])} used {_num(tool['median']['input_tokens'])} input tokens "
        f"with Reticule and {_num(full['median']['input_tokens'])} with all notes pasted.</li>"
        for size, tool, full in pairs
        if size == high
    )
    return f"""<div class="takeaway" id="token-efficiency">
<p class="label">{_num(runs)} runs · What we learned</p>
<h3>Median input tokens per question at {_num(high)} notes</h3>
<ul>{comparisons}</ul>
<p>Both models got every question right with either source of memory.
At {_num(low)} notes, pasting used fewer input tokens. At {_num(high)} notes,
retrieval used fewer. A connector adds instructions and tool descriptions even
for a small notebook. Pasting costs more as the notebook grows.</p>
<p class="small">Each question ran {_num(repeats)} times per model, setup and
notebook size. Only those sizes were measured in the Claude test.
The questions include exact facts, paraphrases, shared notes and a
question the notes cannot answer. These results describe that set of
questions, not the accuracy to expect on every project.</p></div>"""


def _questions(data: dict[str, Any]) -> str:
    questions = "".join(
        f"<li><b>{e(q['id'].upper())}</b> {e(q['text'])}</li>"
        for q in data.get("questions", [])
    )
    return f"""<details class="questions" open><summary>Questions in the benchmark</summary>
<ul>{questions}</ul></details>"""


def body(data: dict[str, Any] | None = None) -> str:
    data = load() if data is None else data
    intro = (
        BACKGROUND
        + """
<section id="benchmark">
<p class="label">Benchmark · Synthetic notes</p>
<h2>How much does the assistant need to read?</h2>
<p>We asked the same questions in fresh conversations. In one setup Claude
could search Reticule for relevant notes. In another we pasted
every note into its prompt. The baseline gave Claude no notes or tools.</p>
<p>This compares retrieval with pasting the whole notebook. We didn’t
benchmark searching files, a coding agent’s own memory, or the walking
example above.</p>
</section>
"""
    )
    if data.get("status") != MEASURED or not data.get("cells"):
        return intro + "<p>Not measured yet.</p>"
    charts = "".join(
        f"<h3>{e(m)}</h3>{_by_question(data, m)}" for m in data.get("models", [])
    )
    about = [
        f"Measured on commit <code>{e(data.get('commit', ''))}</code> on"
        f" {e(data.get('date', ''))}. The number of runs behind each share is in"
        " brackets in the table.",
    ]
    if data.get("notes") == "synthetic":
        about.append("The notes are synthetic.")
    if data.get("scoring"):
        about.append(e(data["scoring"]))
    if data.get("setting"):
        # a sentence of the file, printed as it is written there
        about.append(e(data["setting"]))
    return (
        intro
        + _takeaway(data)
        + _questions(data)
        + "<h2>Right answers</h2>"
        + "<p>The share of answers judged right, per model, memory and size. "
        '<a href="https://github.com/retospect/reticula-mcp/blob/main/docs/trials.md#benchmark-memory-by-reticula-pasted-or-none">Read the original method</a>.</p>'
        + _table(data)
        + '<p class="small">'
        + " ".join(about)
        + "</p>"
        + """<h2>Input tokens per question</h2>
<p>A token is a piece of text a model processes. Each bar shows the median
input tokens for that question, summed across the model calls in a fresh
conversation. This includes instructions, tool descriptions, cached input
and tool replies. The bottom row gives median input and output tokens across all
runs for that setup. The bars in each model’s chart share a scale.</p>"""
        + charts
        + (_retrieval(data["retrieval"]) if "retrieval" in data else "")
    )
