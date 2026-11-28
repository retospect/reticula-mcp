# Open issues for 0.6.0: the five tools, plugins, and a trial harness

Written 28 Nov 2026 (UTC) at the end of a design-and-build session with Reto, as the place to resume from. It lists what is undecided, what is not built and what is not verified. What was built is described in `AGENTS.md` (section "The tools") and `CHANGELOG.md` (Unreleased).

## State of the work (28 Nov 2026, night; resume here)

**reticula-mcp, branch `path-tools`, nothing pushed.**

- `5b3264d`: the four tools over one dispatcher, as the first session left them.
- `4e88579`: five tools. The search is a tool of its own, `search`, and takes no path; the tools are the host's and a tag names one; a plugin that cannot be loaded stops the start. Its commit message lost three path names to the shell and ends in a stray `EOF`; the commit itself is whole.
- After it, "Reticula is a host of mcp-dispatch": `src/reticula_mcp/dispatch/` and `tests/test_dispatch_registry.py` are gone, the dispatcher is the library. `host.py` builds a `Dispatch` (`dispatch()`: Reticula's tools, the plugins under `reticula.plugins`, the instructions as the initial message) and mounts it on the server. `uv run mcp-dispatch check` passes and compares the paths with `tests/contract/actions.json`; a test runs the same check. 3650 passed, 19 skipped, ruff and mypy clean; `scripts/smoke` (14 steps) and `scripts/oauth-client-check` (12 steps) passed against a live server. The tools, the paths and their arguments did not change (`tests/contract/` is as before).
- The builder's guide is `uv run mcp-dispatch guide`; `agent_instructions/write-a-published-method.md` holds only what is Reticula's own (`Call`, the entry point group, `calls.call`, the contract, the trials).

**Before this branch can be merged or deployed.**

- `mcp-dispatch` is not on PyPI. `pyproject.toml` takes it from the checkout beside this one (`[tool.uv.sources]`), so `uv sync --locked` in CI, `scripts/check-wheel` (it installs the wheel into an empty environment) and the image (`deploy/requirements.txt`, pinned by hash) cannot get it. Once 0.1.0 is published: remove that table, run `uv lock`, add the release to `deploy/requirements.txt`.
- The model trials of the 0.6.0 texts (below, "Not verified").

**mcp-dispatch, a repository of its own at `../mcp-dispatch`, four commits on `main`, nothing pushed or tagged.**

- Licence: MIT (Reto, 28 Nov 2026: "Ok MIT it is"). He wants it to become a reference that many build on; a plugin or host that imports an AGPL library would have to be open itself. Reticula stays AGPL-3.0-or-later.
- PyPI: a pending trusted publisher for the project `mcp-dispatch`, repository `retospect/mcp-dispatch`, workflow `workflow.yml` (set up by Reto). The workflow files are written.
- What it holds: the dispatcher without any import of Reticula; `Dispatch`, a host in a few lines (tools, `find_plugins`, `add`, `add_initial_message` with a limit of 2000 characters, `skill`, `best_skills`, `server`, `mount`); skills as markdown files with a header (`title`, `summary`, `answers`) and a generated `skills/index.json`; the command line `mcp-dispatch guide | guide host | check | update | help <path> | call <tool> [<path>] [<key>=<value> ...]`. The guides ship in the wheel (`agent_instructions/plugin.md`, `host.md`). README for a person, `AGENTS.md` for work on the library, with a list "Known and open".
- Tests: 595, written for the most part by two passes of a subagent that also reported the defects the passes found; those are fixed and pinned.
- **The command line that calls actions** is built in the library: `mcp-dispatch call create shelf/add title=Dune` makes the call an assistant would make. A host names what its actions get as `call`. Reticula names none, so `uv run mcp-dispatch call ...` here answers that the action got no `call`; `check` and `help` work. To make it work, Reticula would name a function that opens a connection and a transaction, sets up the key store and says who is calling: that is a new way for an operator to act as an account and is Reto's to decide.

**The trial of the guide** (`../mcp-dispatch/trials/README.md` has the record; rows in `trials/results/guide.jsonl`).

- A fresh assistant (`claude -p`, none of the machine's settings) gets a small host project with no plugin, whose `AGENTS.md` has the one line that points to `mcp-dispatch guide`, and one request as a person would make it. Judged from what it left.
- Pilot, 4 runs: all done; both Haiku runs wrote a blank for a number in a skill's example call (`"count": <how many>`), which is not JSON.
- Round one, 48 runs, two arms interleaved, 12 per arm and model, 3.13 USD: the guide as it was against a guide that says how a blank is written and whose example is one plugin that passes. All 48 finished and read the guide first. Runs in which no check ever named a problem: 16 of 24 against 24 of 24; on Haiku 5 of 12 against 12 of 12. The better guide is the one in the library now.

**Said by Reto in this session and built or still to build.** The guide is for assistants, the README for people, and the guide does not live under `.devin/`. A host is set up in a few lines (his sketch: the verbs, find the modules, add parts to the initial message, serve). The initial context stays small. For precis, one or two skills and one or two fisheyes are handed to an agent at the start, chosen by the router or hardwired, and may come from the database: that is the answer of a first action, since a server has one initial message (`registry.best_skills` picks them). Subagents are used for tests. "The commandline interface kind of falls out from the exposed methods": built as `mcp-dispatch call`.

## Answered by Reto on 28 Nov 2026 (second session)

His words are quoted. The reading under each is the builder's; what is marked "to confirm" is not settled. The full suite was run again before this was written: 3707 passed, 19 skipped, ruff and mypy clean.

- **The tools come from the host (item 1).** "I think we decided, read, create, delete, share; but these are just the methods that are exposed. [...] the user can register these, ie mcp-dispatch::init(self, [list of method names]) and we do things with reflection/lookup. Also, if a package that uses the mcp-dispatcher has an mcp-dispatch tag on a method that is not registered, it should fail loudly." Reading: the four levels stand for Reticula. The library fixes no list of tools: the host hands it its tools, a tag names one of them, and a tag that names a tool the host did not register stops the start. Today `TOOLS` is a constant in `dispatch/tags.py`, and `load_entry_points` logs a plugin that fails to load and leaves it out. Decided in the same session: Reticula keeps `get`, `create`, `destroy` and `share`, and they are the library's default set. A plugin names a tool by its name; the host gives each tool of its own a description, its annotations and whether it writes.
- **The search is built in.** "search is built in, because we need it for skills, and the others should use the same search?" Reading: the search belongs to the library, as help and `calls` do; packages feed it and bring no way of their own to search. Today each package's `@searches` method returns finished text and the answers are printed one after the other. Decided in the same session: the search is a tool of its own, `search`, the one tool the library always registers ("that's how you search skills"); the kind stays `t`. The path `search` through `get` then goes: one way to do it.
- **Skills (item 6).** "these are registered by the plugins, and behave like note searches. Something like search({c=skill q=...}). I think a json file is the most flexible thing, mcp-dispatch sets a template." Reading: a plugin ships its how-tos as skills in a JSON file whose form the library sets, and they are found through the one search. Reticula's how-tos then become skills of the shipped plugin. Decided in the same session: how-tos are skills; the starter stays a note and names the search for skills and the search for notes. A skill is a markdown file with a header (title, summary, the questions it answers), the form of the 316 skill files of precis; the library reads an index when it starts and a body when asked, and gives a check to run in CI. Open: the index is generated from the headers or written by hand, not both. The loader (`content/bootstrap.py`) creates and updates shipped notes and has no step for a file that is gone, so the how-to notes of an existing database need one. Skills are matched by their words, the notes by meaning: until the library can be handed an embedder, a how-to is harder to find as a skill than as a note.
- **Where the dispatcher lives (item 9).** "../mcp-dispatch or you propose a better one." A repository of its own beside this one. No project of these names on PyPI on 28 Nov 2026: `mcp-dispatch`, `reticula-dispatch`, `verbpath`, `toolpath`, `fewtools`, `mcp-paths`, `mcp-verbs`. Taken: `pathtools`, `mcp-router`, `switchyard`, `turnstile`, `mcp-turnstile`, `mcp-switchboard`.
- **The harness (item 10).** "Each module has its own trial kit, the reusable harness lives in the mcp-dispatch." Reading: the runner, the arms, the mock server, the counting and the stored rows are the library's; scenarios, starting state and judging are each project's.

- **Who reads the library.** "this mcp-dispatch tool is llm read only - it's a framework that LLMs need to do their interface. It should come with a readme that explains to the human what its good for, and a clear pointer for the LLM to explain how to make it work - ie, setup, the test /updater that makes the skills consistent, the linting things to do on the methods that are exposed, the general strategy (what's the using modules job, what the annotations and doc expectations are etc.)" Reading: a short README for a person, and one guide for the assistant that builds on the library. The guide ships inside the package and a command prints it, because that assistant works in the using project and never opens the library's repository; the using project's `AGENTS.md` names the command in one line. What exists and moves there: `.devin/skills/write-a-published-method/SKILL.md` (the guide, still written for Reticula), the checks in `tests/test_dispatch_docs.py` (an action is documented in full, every example call is accepted) and `scripts/gen_contract.py` (the updater for the pinned paths). They become one check and one updater of the library, which also cover the skill headers and the index. A using module is one of two things, and the guide has a part for each: a plugin (tagged methods with hints and docstrings, skills, an entry point, its scenarios) and a host (the set of tools, the texts a client reads first, the transaction, identity and limits). Reticula is both.

## Waiting for a decision by Reto

1. **Risk levels** (answered above, one point to confirm)**.** Reto, asked which action goes through which tool: "2 seems the consensus, yes, the kind of changes in general." Read as: decided, an action's tool follows the kind of change it makes. `AGENTS.md` still says "proposed by the builder, not ruled on"; change it once the reading is confirmed.
2. **`share` asks like `destroy`.** The `share` tool carries the "destructive" annotation so that clients prompt before it. Confirm or drop.
3. **`include_superseded`** is the one long argument name left beside `t`, `q` and `hops`. Shorten it or keep it.
4. **A list in `t`** for the same words in several kinds. Today `t` is one kind and several kinds are several calls in one `calls` list; a list is refused with that hint. Not built.
5. **Search without `t` and skills.** Without `t` every package answers whose search takes the arguments. The shipped plugin ships no skill, so today only notes answer. Once a plugin ships skills they appear in every plain search: wanted, or only with `"t": "skill"`?
6. **One home for how-tos** (answered above, one point to confirm)**.** Reticula's how-tos are instruction notes (content lane, signed, in the database). Plugins ship skills as files beside their code. The three skills first written for the shipped plugin were removed as duplicates. Decide whether the instruction notes move to skills, or stay.
7. **Batch.** Up to 20 calls, each in its own transaction, no all-or-nothing. Both are the builder's reading of "runs each and reports on all".
8. **Tests still name handlers.** MCP-level tests call `as_call("put", {...})` (`tests/helpers.py`), which turns a handler's name and arguments into the real call. Rewrite the call sites, or keep the helper.
9. **Where the dispatcher lives** (done)**.** A repository of its own, `../mcp-dispatch`, named `mcp-dispatch`, MIT; Reticula depends on it. One distribution: what a plugin imports needs pydantic only, what a host serves with is behind the extra `mcp`.
10. **Where the trial harness lives** (answered above)**:** this repo, or shared with precis (which has `scripts/skill-eval`).

## Not built

- **Core does not store what an action returns** (precis `me803106`). The shipped plugin writes through the lane handlers. Until this exists a plugin has no clean way to store a new kind.
- **A result object.** Agreed in outline: an action returns one object with text, tables, a list of hints, warnings and, for a write, what to store; a bare string stays allowed. Hints are plain text naming the exact call (`calls.call(...)`), since there is one call syntax now. An error should be able to carry the same hints; `errors.py` takes one string today.
- **Tables** rendered in one place (TOON for MCP, text or CSV on a command line). Whether TOON reads better or costs fewer tokens than a markdown table is not measured.
- **A command line over the same registry** is built in the library (`mcp-dispatch call`). Not built: Reticula's side of it, what an action gets as `call` there (see "State of the work").
- **Plugin tables and migrations.**
- **The kind check:** `kinds` on an action is shown in help; core does not check an id's kind against it (`me804046`).
- **One ranked search across packages** (`me802963`): packages answer one after the other, each under its name.
- **Skill search by meaning.** Skills are matched by word overlap. Proposed: each skill carries a title, a one-line summary and three to six `answers:` (questions in the words a person would use), each embedded on its own; the body is indexed for keywords only. Precis skill files already have this front matter.
- **Binary and typed content.** Everything in and out is text. MCP results can carry images, audio and embedded resources with a MIME type; arguments cannot. Structured JSON results stay off in `server.py`.
- **Contract version for plugins:** a plugin should say which version of the contract it was written for (precis does this with `plugin_api`).

## Not verified

- **No model trial of 0.6.0.** Every text an assistant reads changed: the instructions, the four tool descriptions, the starter, the how-tos, every `next:` line, and the first answer of `delete`, which had been trialled word for word. The rule in `AGENTS.md` (scenario 3, and 4, 18 and 22, on Haiku and Sonnet) has not been met.
- **No upgrade of an existing 0.5.0 database.** By the docstring of `content/bootstrap.py` the instruction notes get a new version on `migrate` when their text changed; this was not run. Activity rows written before keep the old tool names.
- **The MCP glue reaches into a private part of the SDK** (`mcp._tool_manager._tools`, a subclass of its `Tool`). There is an open dependabot branch for `mcp` 2.3.0; whether the glue survives it is not checked.
- **`search` as a fifth tool against `start` first.** A tool called `search` is an obvious first call, and `start` first is the count these texts lost most easily (`docs/trials.md`, rounds ten and fourteen). To be run as two arms: the search as a tool, and as a path through `get`.
- **Which clients pass extra keys** beside `path` to a tool whose schema declares only `path` and `calls` with `additionalProperties: true`. Works with the MCP Python SDK client; not tried with Claude Code, claude.ai, Codex or Kimi.
- **Claims carried over from the 27 Nov design notes** and still unchecked: the token cost of short against long argument names; how clients treat tool results that look like tool calls.

## The trial harness (the runner is built in the library; Reticula's kit is not)

What exists: the method and 49 scenarios in `docs/trials.md` (the code that ran them is not in the repo); precis's `scripts/skill-eval` (YAML cases, a free replay runner, an executed runner over `claude -p`, cost caps, per-model reports, paired conditions). `claude`, `codex` and `kimi` are installed on Reto's machine.

Agreed in outline:

- **An arm is a git ref**: a worktree, its own server and its own empty database. Arms run interleaved in one batch, because the same texts gave 0 skipped of 156 in five batches and 7 of 144 in the next four.
- **Models**: Haiku as the bar, one stronger model beside it. Codex and Kimi later, once checked that they run headless with only our tools.
- **Conditions**: cold (only what a client gives: the handshake instructions, the tool descriptions, and whatever the agent then fetches itself, the start reply, `?` help and how-tos included), supplied (the how-to or the action's help put in front of the agent), and paired (both; a failure that goes away when supplied is a retrieval miss).
- **Two kinds of run**: full runs judged from the stored state; and fishing, where the session ends at the first tool call (or the first matching one) against a server whose calls are recorded and answered from a canned reply. Fishing covers the first-call gate, tool and path choice, argument names and whether `?` is asked; it cannot show recovery, multi-step work or outcomes. The mock is generated from the real registry, not written by hand.
- **Counted**: start first, searched before writing, errors, refused calls, `?` calls, calls over the minimum for the task, turns, tokens, cost, time.
- **How much**: a reply or hint, the scenarios that produce it, about 12 runs per arm; anything read before the first call, the gate scenarios on two models, 30 or more per arm; a release, the whole corpus. No failures in n runs still allows a failure rate of about 3/n.
- **Over time**: every run stored as a row (scenario, commit, hash of the texts, model, client version, batch, outcomes, cost). The comparison is always against a control arm in the same batch; a running estimate per scenario, model and text version is kept beside it, older batches counting for less. Run in blocks and stop early when the answer is clear.
- **For self-improvement**: a held-out set of scenarios, the winner confirmed in a fresh batch, no automatic merge.
- **First cases**: "change Paris to London" in five variants (own note named; no tool or id named; two similar notes; the note is Ben's; a cold new conversation).

Open for the harness:

- Time and cost per run of a Reticula scenario are not known; `docs/trials.md` records neither. The guide trial of the library measured its own: a Haiku run about a cent and a minute, a Sonnet run 12 cents and 40 seconds, four runs at a time without a rate limit being met.
- Whether `claude -p --max-turns 1` stops cleanly after the first tool call; reading the stream and ending the session is the safe way.
- Provider rate limits for runs in parallel.
- A batch uses Reto's Claude account. The guide trial ran on his word ("do that experiment"); a batch of Reticula scenarios is not run without his go-ahead.

## Next steps, in the order discussed

1. Confirm the items under "Waiting for a decision" that block others: 1, 6, 9, 10.
2. Build the harness's first slice: scenario 3 and the five edit cases, two arms, Haiku, fishing and full runs, rows stored; measure time and cost.
3. Run the gate scenarios on the 0.6.0 texts.
4. The result object with hints and tables; then storing what an action returns.
5. Publish `mcp-dispatch` 0.1.0, then take the path source out of `pyproject.toml` and pin the release for the image.
6. Federation, after 0.6.0.
