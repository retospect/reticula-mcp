# Open for 0.6.0

Resume here. This file holds only what is undecided, not built or not verified. What was specified and is built is described by the code, `AGENTS.md` ("The tools"), `CHANGELOG.md`, `trials/README.md` and `docs/trials.md` ("The five tools of 0.6.0"). How it was decided, with Reto's words, is in `docs/archive/0.6.0-design-record.md`, which is not kept up to date.

Branch `path-tools`, nothing pushed. The library is `../mcp-dispatch` (MIT, public on GitHub, branch `main`).

## Where things stand (29 Nov 2026, afternoon; resume here)

**Published.** `mcp-dispatch` 0.1.1 is on PyPI (tag `v0.1.1`, publish run green). 0.1.0 was tagged and never published; its tag is still on GitHub. The library's `main` is pushed. Its working tree has changes that are not the builder's and are not committed: a new `docs/services.md`, `docs/services-tried.sql` beside it (what the specification marks as tried and measured, to run again) and a paragraph in `AGENTS.md`. It is a specification of 29 Nov, services for plugins, with nothing of it built ("Not built", below). Reto, 29 Nov, on what comes after this file is updated: "we'll take it from there."

**The stateless plugin package** is `../precis-static` (Reto: the name stays), two commits, no remote. Plugins `calc`, `time`, `random`, `chem` for any mcp-dispatch host, also listed under `reticula.plugins`; three how-to guides; 1549 tests at the last full run. Its `uv.lock` is changed and not committed (the library at 0.1.1, from the checkout). Try it: `cd ../precis-static && uv run mcp-dispatch call get calc/eval "q=3 ft to m"`. Its `calc` walks an expression as a syntax tree and never calls `eval`; that interpreter has had no red-team pass of its own, and time and memory are not bounded.

**Not switched to PyPI yet.** Reticula and precis-static still take the library from `../mcp-dispatch` (`[tool.uv.sources]`). To do: require `mcp-dispatch>=0.1.1,<0.2` (the upper bound moves only when the library's interface changes), drop the path source, `uv lock`; for Reticula also pin the release in `deploy/requirements.txt` and run `scripts/check-wheel`. Three sentences say that the library is not on PyPI and go with the switch: `AGENTS.md` ("Until `mcp-dispatch` 0.1.0 is on PyPI"), the comment above `[tool.uv.sources]` in `pyproject.toml`, and the same comment in `../precis-static/pyproject.toml`.

**Reticula's working tree** is clean. The second session of 29 Nov is committed: Reto's rulings recorded in `AGENTS.md`, the tests that go through the server rewritten to send the real call (the helper `as_call` is gone), this file cut down, and `docs/archive/`. The full suite ran after the code changes: 3741 passed, 19 skipped, ruff and mypy clean. `uv.lock` (the library at 0.1.1, still from the checkout) is a commit of its own; that change is not from that session. A local branch `trial/w`, an arm of the trials of 29 Nov, is left over; no worktree hangs on it.

**precis-mcp was not changed.** Its `calc` kind gives the expression to `sympy.sympify`, which is Python's `eval`, so an expression can run a shell command. Reto: do not fix it there; the calculator's place is precis-static. The worktree started for a fix is removed; one Docker volume is left, `precis-test-calc-no-eval_gate-cache`.

**Decided by Reto on 29 Nov.**

- Skills are found by meaning: the library embeds them with fastembed by default, with an opt-out. No custom embedder for now.
- `random/slug` mints random characters. The words-for-a-number code of precis (`handle_words`) was not copied; it would fit.
- For the services for plugins (`../mcp-dispatch/docs/services.md`, where each is quoted): a plugin whose need is not met answers "not set up here" and does not stop the host; no command prints a secret; the key that seals the secrets is named by its path, never given as a value; Postgres is the one backend, with psycopg and plain SQL and no ORM; each service is a package of its own and the library gets only the mechanism; the names Reto owns on PyPI are free to use where the purpose is the same.

**Proposed by the builder, no word yet.**

- `path` stays `path` (not `p`): one word, trialled as it is, and a change breaks every example.
- `mcp-dispatch help` prints aligned tables for a person, with a flag for the exact text an assistant gets; the text for assistants stays compact.
- `calc` and `time` are split from one `__init__.py` each into modules; the plugin class stays in the package folder, because `skills/` is looked for beside it.

**Next, in this order.**

1. Skill search by meaning in the library: title, summary and each `answers` line embedded, ranked by the closest; word overlap as tie-breaker and when opted out. Open inside it: when the model is loaded (at start, or at the first search) and what happens when it cannot be (no network): the builder would load at the first search and fall back to words with a line that says so. The bar for naming a guide in a plain search becomes a similarity, chosen from paraphrase tests. The library's `AGENTS.md` ("Not built") still says "a host's embedder" and is corrected with this step.
2. Terminal tables for `mcp-dispatch help`.
3. The file split of `calc` and `time`.
4. Reticula and precis-static on the published library.
5. A second red-team pass on calc's interpreter.

## Before this branch can be merged or deployed

- **The library from PyPI**, not from the checkout beside this one: the steps are under "Not switched to PyPI yet" above. Until then `uv sync --locked` in CI, `scripts/check-wheel` and the image cannot get it.
- **The version** is still `0.6.0.dev0`, the changelog's heading is "Unreleased", and `path-tools` is not merged. The upgrade note for 0.6.0 is written (`docs/operating.md`, "Upgrade"); its steps were not run with `docker compose` ("Not verified", below).

## Waiting for a decision by Reto

One is left of the list of 28 Nov; the others are ruled or done and are in the archive and in `AGENTS.md` ("The tools").

12. **What `start` says about the how-to guides.** Today it lists five with a line each (name and summary), about 600 characters of a reply whose starter text is about 4,000. As skills the how-tos are read far more often than as notes (the guide on sharing before 30 of 30 shares, against 11), which costs four calls a share. Reto, 29 Nov: a select set, and a question like this is trialled in the application itself. Proposed: list only the guides whose common case the starter does not cover (organise notes, find a person, report a problem) and leave sharing and tagging to the search. Not decided: whether that arm is run before the release or after it.

Not on this list and also waiting for Reto: the twelve open points of `../mcp-dispatch/docs/services.md` ("Ruled, and open"), and in its table "Package names" what becomes of `acatome-chat`, which requires `gripe-mcp` and `perplexity-sonar-mcp` without an upper bound.

## Not built

- **Core does not store what an action returns** (precis `me803106`). The shipped plugin writes through the lane handlers; until this exists a plugin has no clean way to store a new kind.
- **A result object.** Agreed in outline: an action returns one object with text, tables, a list of hints, warnings and, for a write, what to store; a bare string stays allowed. Hints are plain text naming the exact call. An error should be able to carry the same hints; `errors.py` takes one string today.
- **Tables** rendered in one place (TOON for MCP, text or CSV on a command line). Whether TOON reads better or costs fewer tokens than a markdown table is not measured.
- **The command line** makes one call a command (`mcp-dispatch call`). There is no shell that stays open, and no way to act for an account without the database URL and the key file.
- **Plugin tables and migrations.**
- **Services for plugins**, specified in `../mcp-dispatch/docs/services.md` and not built. A plugin says what it needs and a host provides it (the mechanism, in the library). On top of that, each a package of its own: one Postgres database with a schema and migrations for each module, secrets and settings, things and links, and the index. It covers two points of this list, plugin tables and migrations and the one ranked search. What it holds beside that:
  - why the tools are as many as they are (fewer, less to read; too few, no way to grant access by risk), and that a service adds no tool;
  - a search hit and the end of a link as `(package, kind, reference)`, and an action that says which kinds it opens, which is the kind check below;
  - its part 6, what changes in Reticula: it provides the services; the pool and the migration runner move out of `db/`, which is frozen; a stub for each node; the search lane cut from `node` and given several texts for one thing, then lifted out. Not solved there: a note cannot link to a plugin's thing and a plugin's thing cannot be in a hub, because both are signed records that name a Reticula address (`docs/format.md`);
  - a gripe box (its part 7, proposed, no word yet): the door built into the library as the package `skill` is, the store a provider. Reticula's debug notes and its guide `report-a-problem` would become that provider;
  - the names of the packages, with a recommendation for each (`gripe-mcp`, `wolfravant-mcp` as the first plugin with a key, `sortie-mcp` for jobs, `phronesitron` for calling models, four new names);
  - the order of building: the mechanism first, then the database, then secrets and settings. It says of itself that 0.6.0 needs none of it and is released first.
- **The kind check:** `kinds` on an action is shown in help; core does not check an id's kind against it (`me804046`).
- **One ranked search across packages** (`me802963`): packages answer one after the other, each under its name.
- **Skill search by meaning.** Decided and first in the order above; today skills are still matched by word overlap.
- **Binary and typed content.** Everything in and out is text. MCP results can carry images, audio and embedded resources with a MIME type; arguments cannot. Structured JSON results stay off in `server.py`.
- **Contract version for plugins:** a plugin should say which version of the contract it was written for (precis does this with `plugin_api`).
- **In the trial kit:** a mock server made from the registry; sessions ended after their first call (the runner can); the other 40 scenarios of `docs/trials.md`; a grader for what the person was told; the supplied and paired conditions; a held-out set of scenarios; stopping a batch early.
- **Trials as part of the library.** The wheel of `mcp-dispatch` holds the runner of one session only. Arms (a commit with its worktree, server and database), the interleaved batch and the report are in `trials/kit.py` here and are not Reticula's own; the library has no guide for trials and no command for them. Proposed: move those three in, leave scenarios, starting state and judging with each host. How much of the kit separates cleanly is not checked.
- **Clients other than Claude Code.** precis has a seam for this (`precis.utils.llm.router`: one request and result shape, adapters for `claude -p`, the Claude agent, `codex exec`, Kimi and OpenAI-compatible models). Reto, 29 Nov: can it be a package of its own? Looked at, not read through: the file is 7,600 lines and reaches into precis's budget, quota, store and workers; the port and the adapters could come out, the policy stays precis's.
- **A package for calling models** (proposed 29 Nov, nothing built). Two lanes behind one request and one result: provider API keys over HTTP, and a vendor's own client run headless (`claude -p`, `codex exec`), which is the only supported way to use a subscription. Actions: which models there are, and send this to model x, with an optional session to continue. Open: who holds a session's transcript (the package, so that any model can continue it, or the vendor's client, which is bound to one machine); "send" discloses text and costs money, so it belongs behind a tool that asks; a cap per call and per account; a subscription login serves only its own account.
- **A package for running a call elsewhere** (proposed 29 Nov, nothing built): a plugin whose actions stand in for another host's and forward the call. Open: who the call is for and why the other host believes it; work that takes minutes.
- **The secret store** is part 3 of `../mcp-dispatch/docs/services.md` (the file `docs/secret-store.md` of the same day is gone) and not built; the two packages above, for calling models and for running a call elsewhere, wait for it. Ruled: in Postgres, the key named by its path, no command prints a secret. Still to rule there: sealing in the process with the key outside the database (its open point 1), no layer of environment variables (2), for Reticula a key file of its own or a subkey of `RETICULA_KEY_FILE` (3), and whether the key is 32 random bytes or a password a person chose (4).

## Not verified

- **The client's own prompt.** Every run of 29 Nov had the system prompt of a chat application. Round ten found that Haiku skips `start` most with the client's own prompt; that setting was not run on 0.6.0 (`--setting client` runs it).
- **Models other than Haiku 5.5 and Sonnet 5.5**, and Sonnet with 9 runs an arm on the gate.
- **The question about standing memory in a conversation about something else** (scenario 22): asked in 5 or 6 of 12 first conversations on 0.6.0. `docs/trials.md`, "Still open".
- **An upgrade with `docker compose` and the image of 0.6.0**, and with assistants connected. Tried: a database made and used by 0.5.0 as released, migrated and served by this tree outside Docker.
- **`mcp` 2.x.** With `mcp` 2.3.0 the glue does not load (`mcp.server.fastmcp` is gone). The requirement `mcp>=1.30,<2` is right, in the library and here; a port to 2.x is work of its own. The glue also reaches into a private part of the 1.x SDK (`mcp._tool_manager._tools`). Dependabot's pull request 5 (`mcp` from 1.30.0 to 2.3.0) is open on GitHub and is not to be merged before that port; `.github/dependabot.yml` has no rule that keeps it from proposing the next major version. Pull requests 1 to 4 (GitHub Actions) are open too.
- **Which clients pass extra keys** beside `path` to a tool whose schema declares only `path` and `calls`. Works with the MCP Python SDK client and with Claude Code 2.1.326. Not tried with claude.ai, Codex or Kimi.
- **Whether `claude -p --max-turns 1` stops cleanly after the first tool call.** Reading the stream and ending the session is the safe way.
- **More than eight runs at a time.** No rate limit was met at eight.
- **The rule for argument names is not in the library's guide.** `../mcp-dispatch`'s guide for plugins says names are short where a short one is plain; it does not say that rarely used ones stay long. That checkout has changes of its own in progress and was not touched.
- **Carried over from the design notes of 27 Nov:** the token cost of short against long argument names; how clients treat tool results that look like tool calls.

A batch of trials uses Reto's Claude account. The batches of 29 Nov ran on his word with a cap of 25 USD and spent 24.11; a further batch needs his word again.

## After the list above

1. Release 0.6.0: the version, the changelog's heading, the upgrade tried with `docker compose`, the merge of `path-tools`.
2. The gate with the client's own prompt, before or soon after the release; the arm for item 12 can run in the same batch.
3. The result object with hints and tables; then storing what an action returns.
4. The services for plugins, in the order `../mcp-dispatch/docs/services.md` gives. Whether they come before or after item 3 is not decided.
5. Federation, after 0.6.0.
