# Open for 0.6.0

Resume here. This file holds only what is undecided, not built or not verified. What was specified and is built is described by the code, `AGENTS.md` ("The tools"), `CHANGELOG.md`, `trials/README.md` and `docs/trials.md` ("The five tools of 0.6.0"). How it was decided, with Reto's words, is in `docs/archive/0.6.0-design-record.md`, which is not kept up to date.

0.6.0 is released: on PyPI since 30 Nov 2026, tag `v0.6.0` on "Release 0.6.0" (`1b525c0`), `main` pushed. The library is `../mcp-dispatch` (MIT, public on GitHub, branch `main`).

## Where things stand (30 Nov 2026; resume here)

**0.6.0 is published** (Reto, 30 Nov: "you can do it"). `main` was pushed and its Check run was green before the tag; the tag's run checked, built and published (`reticula_mcp-0.6.0` wheel and sdist on PyPI). `path-tools` went in with its history (`git merge --no-ff`), because the rows of the trials name its commits, and the branches `trial/*` are pushed too. Ruled by Reto the same day: the line on precis-mcp's calculator in this file may be public, and `RETICULA_EMBEDDER=auto` means the model on every install.

**The release image was tried after the publish**: a clone at `v0.6.0` from GitHub, `compose.yaml` alone, so the package came from PyPI. `docker compose up -d --build --wait` took 18 seconds with the layers of the day in Docker's cache, `/healthz` said 0.6.0, `scripts/smoke` passed (14 steps), and a search for guides went by meaning there ("let my colleague see these notes" found the guide on sharing; an unrelated search answered "No skill matches"). Seen there, and nothing changed for it:

- `mcp-dispatch call` has no host inside the container: it answers `[error:NotFound] no package 'reticula' is installed here`, because the command reads `[tool.mcp-dispatch]` from the `pyproject.toml` of a checkout and the image has none. The changelog names it with `uv run`, from a checkout; an operator of a compose install has no such command.
- The server container used 884 MiB after the first search for guides, against 379 MiB after a start in the drill, before any. One reading each, on two stacks. The library loads its own copy of the model the notes use (Reto, 29 Nov, below: no custom embedder for now). `compose.yaml` and `docs/operating.md` still say about 0.6 GB; the limit is 2 GB, and `reindex` loads the model once more.

**The upgrade was run with `docker compose`** (`docs/operating.md`, "Upgrade" and "Go back to the older version"): 0.5.0 from PyPI, then the image built from the release's tree with `compose.source.yaml`, a client held connected across the switch, back to 0.5.0 without a restore and forward again. Everything held. Two things were seen that the note now says and that nothing changes:

- A client that keeps the list of nine tools is answered `Unknown tool: put` for `put`, and the like for `start` and `delete`, by the SDK and without a word on what to call instead (`profile`, `edit` and `link` are gone too and were not tried). `get` and `search` with the arguments of 0.5.0 are refused with what is missing; `share` was not tried. A line for the old names would be a text an assistant reads, so a case for a trial.
- A call refused before it reaches an action (no path, an unknown argument, an unknown tool) leaves no line in the person's activity log. Whether it should is not decided.

**Kept for a paper** (Reto, 30 Nov: all of the red team and all of the data on how the tools are used). `docs/paper-data.md` lists what there is and where. Done for it: the five arms of the trials whose commits hung on no branch have their branches again (`trial/a`, `trial/b`, `trial/d`, `trial/v1`, `trial/v2`, beside `trial/w`); a snapshot of what no repository holds is in `../reticula-paper-data/` (the transcripts of both kits, the client's copies of the 1,627 runs, which the client would delete by itself, the Codex briefs and reports, a bundle of each of the three repositories, the logs of the upgrade drill). Not found on this machine: transcripts and code of the rounds before 29 Nov, and the reports of the security reviews.

## Where things stood on 29 Nov 2026, 23:00 UTC

**Published.** `mcp-dispatch` 0.2.0 is on PyPI since 29 Nov, 22:26 UTC (tag `v0.2.0`; the Check run on `main` and the publish run green): how-to guides found by meaning, `help` as tables. 0.1.1 was the first on PyPI; 0.1.0 was tagged and never published. The library's `main` is pushed, with the specification of the services for plugins (`c5107cd`: `docs/services.md`, `docs/services-tried.sql`), of which nothing is built ("Not built", below). What 0.2.0 is, as Reto ruled it on 29 Nov:

- fastembed is a dependency of the library; `skill_search="words"` is the opt-out; the model is `BAAI/bge-base-en-v1.5`, loaded at the first search that needs it, and when it cannot be, the search goes by words and says so.
- A search for guides that none is close to answers "No skill matches" (Reto: "keep no match"). The bar is a similarity over .47.
- A search that names no kind names a guide beside the notes only above .62, within .10 of the closest guide, and when the search has two words that are not stop words (Reto: "lower the bar"; the first measurement had it at .77, where 4 of 156 paraphrases named their guide; now 88 do, and none of 40 unrelated searches). The distance to the closest and the word rule are the builder's, not ruled in so many words.
- `mcp-dispatch help` prints tables, `help --exact` the text an assistant gets. The name of the flag and which of the two is the default are the builder's choice; Reto has not said.
- Tried before the merge (Reto: "yes"): the library's guide trial, 48 runs, both arms finished every run (its `trials/README.md`, round two, $3.14); Reticula's gate on Haiku, 96 runs, in which no assistant searched for a guide (`docs/trials.md`, "On the library that finds guides by meaning", $0.93). Sonnet's gate was not run. The bars rest on one calibration set of 13 guides (`tests/test_skill_relevance.py` there).

**The stateless plugin package** is `../precis-static` (Reto: the name stays), no remote. Its `main` is as it was (`be11ed6`: `calc`, `time`, `random`, `chem`; 1549 tests; requires `mcp-dispatch<0.2`, so it cannot be installed beside this branch). Its branch `next` (`1e91da0`) holds everything since, merged and green (2135 passed, 2354 behind a marker; ruff, mypy and the check clean), and is not merged into `main`:

- the split of `calc` and `time` into modules (Codex, brief 3), with help and answers byte for byte the same;
- a fifth plugin, `words` (`words/of`, `words/read`): an id's last bits as words, 7 bits a word, the caller asks for bits; the lists are those of precis;
- the audit of calc's interpreter against its rule (Codex, brief 4, `../codex-work/reports/4-calc-audit.md`): 15 defects, each with its test first, and an inventory of every name and method under `docs/calc-audit/`. It took mathematics away: 49 names, alphabetic symbol ranges, keyword spellings and solver words not on its lists; a conversion now copies pint's registry (about 14 ms). Open after it: ordinary mathematics fills sympy's process-wide caches; `nsolve` still makes numeric code from an expression. Reto has not read its report;
- the requirement `mcp-dispatch>=0.2.0,<0.3`.

Reto, 29 Nov, on what a red-team pass finds: kept as tests in `tests/test_calc_guard.py` and run with the suite every time; only a large enumeration goes behind a marker. Time and memory of `calc` are still not bounded.

**On the published library.** Reticula requires `mcp-dispatch[mcp]>=0.2.0,<0.3` (`bb78e28`); `uv.lock` and `deploy/requirements.txt` hold 0.2.0 from PyPI. The host says how the guides are searched (`host.skill_search`): by meaning where the notes are, by words with `RETICULA_EMBEDDER=hash`, which the tests run on, and it points the library to the model files of the notes' embedder. After it: 3758 passed, 6 skipped, ruff and mypy clean, `scripts/check-wheel` ok on a wheel of this tree. Not seen: the Check run on GitHub, since nothing of Reticula is pushed. To try a change of the library here before it is released, `AGENTS.md` ("The tools") says how.

**Reticula's working tree** is clean. The second session of 29 Nov is committed: Reto's rulings recorded in `AGENTS.md`, the tests that go through the server rewritten to send the real call (the helper `as_call` is gone), this file cut down, and `docs/archive/`. The move to the library's 0.2.0 and its trial are two commits of the evening (`43e5493`, `bb78e28`). The local branches `trial/*` are arms of the trials of 29 Nov and stay (`docs/paper-data.md`); no worktree hangs on them.

**precis-mcp was not changed.** Its `calc` kind gives the expression to `sympy.sympify`, which is Python's `eval`, so an expression can run a shell command. Reto: do not fix it there; the calculator's place is precis-static. The worktree started for a fix is removed; one Docker volume is left, `precis-test-calc-no-eval_gate-cache`.

**Decided by Reto on 29 Nov.**

- Skills are found by meaning: the library embeds them with fastembed by default, with an opt-out. No custom embedder for now. Ruled later that day: fastembed is a dependency of the library and not an extra, and the opt-out is at run time; the model is `BAAI/bge-base-en-v1.5`, as for Reticula's notes; it is loaded at the first search, and when it cannot be, the search goes by words and says so in one line.
- The switch to the published library comes first (done, above).
- `random/slug` mints random characters. Words for an id are a plugin of precis-static, `words` (ruled 29 Nov: both hosts are to share it; the front of a key is cut off and its end is named; the caller asks for a number of bits and gets the fewest words that carry them; when a name fits several, the person is asked). Built (`1a55ca8`), on precis-static's branch `next`, not merged into its `main`. Not done: Reticula's word handles (`handle_words.py`, `search/handles.py`, the SQL function `handle_number` of migration 0352) still use their own copy of the lists and read them another way (the top of an address's last 28 bits first, four words at most), so a note's words would change when Reticula is moved over; they are off by default.
- For the services for plugins (`../mcp-dispatch/docs/services.md`, where each is quoted): a plugin whose need is not met answers "not set up here" and does not stop the host; no command prints a secret; the key that seals the secrets is named by its path, never given as a value; Postgres is the one backend, with psycopg and plain SQL and no ORM; each service is a package of its own and the library gets only the mechanism; the names Reto owns on PyPI are free to use where the purpose is the same.
- The package names (open point 9 of that file, its table "Package names"), ruled later on 29 Nov and not yet written into that file. Reused for the same purpose: `gripe-mcp`, `wolfravant-mcp`, `perplexity-sonar-mcp`, `tubescribe-mcp`, and later `sortie-mcp` for jobs (Reto: it is his, and he thinks nobody uses it) and `phronesitron` for calling models. Each keeps its repository on GitHub (`retospect/<name>`); all six and `acatome-chat` are cloned beside this one since 29 Nov, untouched. Two are ahead of what PyPI has, so "above every version uploaded" is not enough for them: `sortie-mcp` says 0.2.0 (PyPI 0.1.13) and `phronesitron` 1.0.0 (PyPI 0.1.8, last commit 25 Nov). `gripe-mcp` is LGPL, the others GPL as precis is. For each: what is in it is removed and it is set up anew with what moves out of precis. `acatome-chat` gets a last release that requires `gripe-mcp<0.2` and `perplexity-sonar-mcp<0.3`, before either name is used again. Not ruled in so many words: the four new names (`mcp-dispatch-postgres`, `-secrets`, `-things`, `-index`, all free on PyPI on 29 Nov); Reto asked for them so as to get them ready.

**Proposed by the builder, no word yet.**

- `path` stays `path` (not `p`): one word, trialled as it is, and a change breaks every example.
- `--exact` as the flag of `mcp-dispatch help`, and tables as the default (released in 0.2.0).
- The plugin class of each precis-static plugin could move from `__init__.py` to `plugin.py` in the same folder (the library looks for `skills/` beside the file of the class, not in `__init__.py`). The builder would leave it.

**`../codex-work/`** (not a repository) holds the four briefs, the clones Codex worked in and its reports. All four ran; brief 4 was stopped by OpenAI's filter in its first wording and ran in a second (`codex-sol-brief-4-calc-audit.md`). Everything of it is merged where it belongs: briefs 1 and 2 are in the library's 0.2.0, briefs 3 and 4 on precis-static's `next`.

## Left over from the release

- **`RETICULA_EMBEDDER=auto` means the model on every install** (ruled, above). fastembed comes with the library, so an install without the extra, which used the hash embedder, uses the model from 0.6.0 on and fetches its files at the first search or write. The image is as before. It is in `README.md` and `CHANGELOG.md`.
- **precis-static's `next` is not merged**, and its `main` cannot be installed beside this branch (above).

## Waiting for a decision by Reto

One is left of the list of 28 Nov; the others are ruled or done and are in the archive and in `AGENTS.md` ("The tools").

12. **What `start` says about the how-to guides.** Today it lists five with a line each (name and summary), about 600 characters of a reply whose starter text is about 4,000. As skills the how-tos are read far more often than as notes (the guide on sharing before 30 of 30 shares, against 11), which costs four calls a share. Reto, 29 Nov: a select set, and a question like this is trialled in the application itself. Proposed: list only the guides whose common case the starter does not cover (organise notes, find a person, report a problem) and leave sharing and tagging to the search. Not decided: whether that arm is run before the release or after it.

Not on this list and also waiting for Reto: the open points of `../mcp-dispatch/docs/services.md` ("Ruled, and open"), of which point 9, the package names, is ruled but for the four new ones ("Decided by Reto", above).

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
- **An upgrade on Linux, and an assistant in a conversation that began before the switch.** Tried on 30 Nov with `docker compose`, on a Mac: the upgrade with the image built from the release's tree and a session of the MCP Python SDK held connected (`docs/operating.md`, "Upgrade"), and after the publish a new install with the image from PyPI (above). An upgrade from 0.5.0 onto the image from PyPI was not run.
- **`mcp` 2.x.** With `mcp` 2.3.0 the glue does not load (`mcp.server.fastmcp` is gone). The requirement `mcp>=1.30,<2` is right, in the library and here; a port to 2.x is work of its own. The glue also reaches into a private part of the 1.x SDK (`mcp._tool_manager._tools`). Dependabot's pull request 5 (`mcp` from 1.30.0 to 2.3.0) is open on GitHub and is not to be merged before that port; `.github/dependabot.yml` has no rule that keeps it from proposing the next major version. Pull requests 1 to 4 (GitHub Actions) are open too.
- **Which clients pass extra keys** beside `path` to a tool whose schema declares only `path` and `calls`. Works with the MCP Python SDK client and with Claude Code 2.1.326. Not tried with claude.ai, Codex or Kimi.
- **Whether `claude -p --max-turns 1` stops cleanly after the first tool call.** Reading the stream and ending the session is the safe way.
- **More than eight runs at a time.** No rate limit was met at eight.
- **The rule for argument names is not in the library's guide.** `../mcp-dispatch`'s guide for plugins says names are short where a short one is plain; it does not say that rarely used ones stay long. That checkout has changes of its own in progress and was not touched.
- **Carried over from the design notes of 27 Nov:** the token cost of short against long argument names; how clients treat tool results that look like tool calls.

A batch of trials uses Reto's Claude account. The batches of 29 Nov ran on his word with a cap of 25 USD and spent 24.11; a further batch needs his word again.

## After the list above

1. Release 0.6.0: done, 30 Nov.
2. The gate with the client's own prompt, before or soon after the release; the arm for item 12 can run in the same batch.
3. The result object with hints and tables; then storing what an action returns.
4. The services for plugins, in the order `../mcp-dispatch/docs/services.md` gives. Whether they come before or after item 3 is not decided.
5. Federation, after 0.6.0.
