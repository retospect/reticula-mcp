# Open issues for 0.6.0: the five tools, plugins, and a trial harness

Written 28 Nov 2026 (UTC) at the end of a design-and-build session with Reto, as the place to resume from. It lists what is undecided, what is not built and what is not verified. What was built is described in `AGENTS.md` (section "The tools") and `CHANGELOG.md` (Unreleased).

## State of the work (29 Nov 2026; resume here)

**One thing is left: `mcp-dispatch` 0.1.0 is not on PyPI, and Reto said to leave it and work locally for now** (29 Nov). Everything else on the list of 28 Nov is done. Reto's answers of 29 Nov, asked once before the work: publish (create the repository, push, tag), run the model trials with a cap of 25 USD, make `mcp-dispatch call` work on Reticula, amend the damaged commit message.

**mcp-dispatch** (`../mcp-dispatch`, MIT, branch `main`).

- Public at https://github.com/retospect/mcp-dispatch, `main` pushed, the check workflow green.
- The tag `v0.1.0` is pushed and nothing was published under it. Its workflow run passed the checks and the build and failed at the last step: PyPI answered `invalid-publisher: valid token, but no corresponding publisher`. The cause is known: the pending publisher on PyPI is bound to the environment `pypi` (Reto, 29 Nov: "Environment name: pypi"), and the publish job named none.
- The fix is on `main` there and pushed (`e68bb86`: `environment: pypi` in the publish job of `.github/workflows/workflow.yml`), with the check workflow not looked at since. The tag still points to the commit before it (`56d87fb`), so a re-run of the failed job would fail the same way. To publish, the tag has to be on a commit that has the fix: either `v0.1.0` is deleted on GitHub and pushed again at `e68bb86` (nothing was published under it, but it rewrites a pushed tag), or the version becomes 0.1.1 with a new tag. Neither was done: Reto said to leave it.
- What 0.1.0 holds beyond the state of 28 Nov: `mcp-dispatch call` enters a host's context once for each call, so a refused call rolls back; a search that names no kind names a how-to guide only when it shares two words with what was asked, three at most, under a line that says what they are; `mcp_dispatch.trials`, the runner for trials, in the package (a session with the tools of an MCP server and nothing else, a system prompt, a conversation resumed for its next turn, an end after the first answered call); the host guide says that a call which has to come first is named in the search's description too. 608 tests.
- Four pull requests of dependabot are open there (versions of the actions). Its update of `mcp` to 2.3.0 fails, which is right: see "Not verified".

**reticula-mcp, branch `path-tools`, nothing pushed.** The commits after "Reticula is a host of mcp-dispatch":

- **How-tos are skills.** The six how-to notes are markdown files with a header in `plugins/reticula/skills/`, with the generated index. `start` lists five of them by name with a line each; the sixth, on standing memory, is pointed to by the first `start` of a connection. The starter stays a note and names the search for skills. `migrate` deletes the how-to notes of an instance that has them (`content/bootstrap.py`: a shipped instruction whose file is gone is tombstoned).
- **`uv run mcp-dispatch call ...` works on Reticula** (`host.shell`): the account is the one `RETICULA_AS` names, each call has its own transaction.
- **The trial kit**, `trials/kit.py` over the library's runner: arms are commits, each with a worktree, an environment, a database and a server; scenarios 3, 4, 18 and 22 and five ways to ask for an edit; rows in `trials/results/reticula.jsonl`.
- **The trials were run**: 1,530 runs, 24.11 USD, Haiku and Sonnet, beside 0.5.0. The record is `docs/trials.md`, "The five tools of 0.6.0". Four changes to texts came out of them and are in:
  1. the search's description says it comes after the start call (`start` first in scenario 4 on Haiku: 58 of 90 before, 90 of 90 with it; with the search as a path of `get` it had been 89 of 90);
  2. the description of `destroy` carries the sentences of 0.5.0's `delete` on what to delete (the note with the date kept in 30 of 30, against 23 of 30);
  3. the first `start` of a connection says "read the instruction" again and the guide on standing memory is not listed among the how-to guides (the question asked in 22 of 24 runs of scenario 18, against 15);
  4. the line of the guide on finding a person says when it is for, and the guide on sharing says that `read` is for when the person asks (the first read in 0 of 30 shares, against 28).
- As it ships, on the gate: `start` first in 132 of 132 new conversations on Haiku (0.5.0: 125 of 132) and 33 of 33 on Sonnet; everything a scenario asks for held in 48 of 48 Haiku runs (0.5.0: 47 of 48) and 12 of 12 Sonnet runs.
- 3741 passed, 19 skipped, ruff and mypy clean; `scripts/smoke` (14 steps) and `scripts/oauth-client-check` (12 steps) passed against a live server of this tree; a database made and used by 0.5.0 as released was migrated and served by it (`docs/operating.md`, Upgrade).
- The message of the commit "Five tools: ..." is whole again (it is `9d4a748` now; the commits after it have new hashes).

**Before this branch can be merged or deployed.**

- `mcp-dispatch` on PyPI (above). `pyproject.toml` still takes it from the checkout beside this one (`[tool.uv.sources]`), so `uv sync --locked` in CI, `scripts/check-wheel` (its last step installs the wheel into an empty environment) and the image (`deploy/requirements.txt`, pinned by hash) cannot get it. Once 0.1.0 is there: remove that table, set the requirement to `mcp-dispatch[mcp]>=0.1.0,<0.2`, run `uv lock`, add the release with its hashes to `deploy/requirements.txt`, and run `scripts/check-wheel`.
- The version is still `0.6.0.dev0`.

**Said by Reto and built** (28 Nov): the guide is for assistants, the README for people, and the guide does not live under `.devin/`. A host is set up in a few lines. The initial context stays small. For precis, one or two skills and one or two fisheyes are handed to an agent at the start, chosen by the router or hardwired: that is the answer of a first action (`registry.best_skills` picks them). Subagents are used for tests. "The commandline interface kind of falls out from the exposed methods": `mcp-dispatch call`.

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
5. **Search without `t` and skills** (built on the builder's reading; to confirm)**.** Without `t` every package answers whose search takes the arguments. The shipped plugin ships skills now. Built: in such a search a guide is named only when it shares two words with what was asked, three at most, after the notes; otherwise the answer is the search of the notes, unchanged. The bar is a guess and has been through no trial of its own. The other answer would be: guides only with `"t": "skill"`.
6. **One home for how-tos** (done)**.** The how-tos are skills of the shipped plugin; the starter is a note. Two things follow that Reto has not ruled on: the hub "Reticula instructions" now holds one note, which `start` prints in full anyway, and is still listed among the hubs shared with the person; and the id of a deleted how-to note answers "withdrawn" with no pointer to the guide.
7. **Batch.** Up to 20 calls, each in its own transaction, no all-or-nothing. Both are the builder's reading of "runs each and reports on all".
8. **Tests still name handlers.** MCP-level tests call `as_call("put", {...})` (`tests/helpers.py`), which turns a handler's name and arguments into the real call. Rewrite the call sites, or keep the helper.
9. **Where the dispatcher lives** (done)**.** A repository of its own, `../mcp-dispatch`, named `mcp-dispatch`, MIT; Reticula depends on it. One distribution: what a plugin imports needs pydantic only, what a host serves with is behind the extra `mcp`.
10. **Where the trial harness lives** (done)**:** the runner is `mcp_dispatch.trials`, in the library's wheel; Reticula's kit is `trials/kit.py`; the library's own kit, for its guides, is its `trials/guide/kit.py`.
11. **The search as a tool, or as a path of `get`.** Reto ruled it a tool (28 Nov). Measured on 29 Nov: as a path it kept `start` first in 89 of 90 conversations of scenario 4 with no word about it; as a tool it needs a clause in its description, and has 90 of 90 with it. Both hold. The tool rests on that clause; a host that builds on the library is told so in the host guide.
12. **A share that reads three guides first.** How-tos are read far more often as skills than as notes (the guide on sharing before 30 of 30 shares, against 11). That costs four calls a share and, before the wording was changed, came with 4 of 138 shares that were read-only or stopped to ask. Whether `start` should list the guides with a line each, or by name only, is open.

## Not built

- **Core does not store what an action returns** (precis `me803106`). The shipped plugin writes through the lane handlers. Until this exists a plugin has no clean way to store a new kind.
- **A result object.** Agreed in outline: an action returns one object with text, tables, a list of hints, warnings and, for a write, what to store; a bare string stays allowed. Hints are plain text naming the exact call (`calls.call(...)`), since there is one call syntax now. An error should be able to carry the same hints; `errors.py` takes one string today.
- **Tables** rendered in one place (TOON for MCP, text or CSV on a command line). Whether TOON reads better or costs fewer tokens than a markdown table is not measured.
- **A command line over the same registry** is built (`mcp-dispatch call`, and `host.shell` for Reticula). It makes one call a command; there is no shell that stays open, and no way to act for an account without the database URL and the key file.
- **Plugin tables and migrations.**
- **The kind check:** `kinds` on an action is shown in help; core does not check an id's kind against it (`me804046`).
- **One ranked search across packages** (`me802963`): packages answer one after the other, each under its name.
- **In the trial kit**: sessions ended after their first call (the runner can; a Haiku conversation costs a fifth of a cent, so whole runs were run); a mock server made from the registry; the other 40 scenarios; a grader for what the person was told; clients other than Claude Code.
- **Skill search by meaning.** Skills are matched by word overlap. Proposed: each skill carries a title, a one-line summary and three to six `answers:` (questions in the words a person would use), each embedded on its own; the body is indexed for keywords only. Precis skill files already have this front matter.
- **Binary and typed content.** Everything in and out is text. MCP results can carry images, audio and embedded resources with a MIME type; arguments cannot. Structured JSON results stay off in `server.py`.
- **Contract version for plugins:** a plugin should say which version of the contract it was written for (precis does this with `plugin_api`).

## Not verified

- **The client's own prompt.** Every run of 29 Nov had the system prompt of a chat application. Round ten found that Haiku skips `start` most with the client's own prompt; that setting was not run on 0.6.0 (`--setting client` runs it).
- **Models other than Haiku 5.5 and Sonnet 5.5**, and Sonnet with 9 runs an arm on the gate.
- **The question about standing memory in a conversation about something else** (scenario 22): asked in 5 or 6 of 12 first conversations on 0.6.0. `docs/trials.md`, "Still open".
- **An upgrade with `docker compose` and the image of 0.6.0**, and with assistants connected. Tried: a database made and used by 0.5.0 as released, migrated and served by this tree outside Docker; and that the standing line of 0.5.0 ("call its start tool") still brings the start call first (40 of 40 on Haiku).
- **`mcp` 2.x.** Checked on 29 Nov: with `mcp` 2.3.0 the glue does not load (`mcp.server.fastmcp` is gone; FastMCP was renamed and other APIs changed). The requirement `mcp>=1.30,<2` is right, in the library and here, and a port to 2.x is work of its own. The glue also reaches into a private part of the 1.x SDK (`mcp._tool_manager._tools`).
- **Which clients pass extra keys** beside `path` to a tool whose schema declares only `path` and `calls` with `additionalProperties: true`. Works with the MCP Python SDK client and with Claude Code 2.1.326 (every run of the trials). Not tried with claude.ai, Codex or Kimi.
- **Claims carried over from the 27 Nov design notes** and still unchecked: the token cost of short against long argument names; how clients treat tool results that look like tool calls.

## The trial harness (built: the runner in the library, the kit in `trials/`)

What was agreed in outline on 28 Nov, kept as the record; what is built of it is in `trials/README.md` and what is not is under "Not built". What existed before: the method and 49 scenarios in `docs/trials.md` (the code that ran them is not in the repo); precis's `scripts/skill-eval` (YAML cases, a free replay runner, an executed runner over `claude -p`, cost caps, per-model reports, paired conditions). `claude`, `codex` and `kimi` are installed on Reto's machine.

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

- Time and cost per run are known now: the four gate scenarios cost 4 cents on Haiku and 60 cents on Sonnet and take 80 to 95 seconds one after the other; a batch of 360 Haiku runs took 25 minutes with eight at a time, and no rate limit was met.
- Whether `claude -p --max-turns 1` stops cleanly after the first tool call; reading the stream and ending the session is the safe way.
- Provider rate limits for runs in parallel.
- A batch uses Reto's Claude account. The batches of 29 Nov ran on his word, with a cap of 25 USD, and spent 24.11; a further batch needs his word again.

## Next steps

1. When Reto wants the library on PyPI: put a tag on a commit of `../mcp-dispatch` that has `environment: pypi` in its workflow (see "State of the work"), and watch the run. Then here: take the path source out of `pyproject.toml`, lock, pin the release for the image, `scripts/check-wheel`. Until then this branch works only beside a checkout of the library.
2. Reto: confirm or change the builder's readings under "Waiting for a decision" (1, 2, 3, 4, 5, 7, 8, 12).
3. Release 0.6.0: the version, the upgrade note with `docker compose`, the merge of `path-tools`.
4. The gate with the client's own prompt, before or soon after the release.
5. The result object with hints and tables; then storing what an action returns.
6. Federation, after 0.6.0.
