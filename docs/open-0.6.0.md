# Open for 0.6.0

Resume here. This file holds only what is undecided, not built or not verified. What was specified and is built is described by the code, `AGENTS.md` ("The tools"), `CHANGELOG.md`, `trials/README.md` and `docs/trials.md` ("The five tools of 0.6.0"). How it was decided, with Reto's words, is in `docs/archive/0.6.0-design-record.md`, which is not kept up to date.

Branch `path-tools`, nothing pushed. The library is `../mcp-dispatch` (MIT, public on GitHub, branch `main`).

## Where things stand (29 Nov 2026, afternoon; resume here)

**Published.** `mcp-dispatch` 0.1.1 is on PyPI (tag `v0.1.1`, publish run green). 0.1.0 was tagged and never published; its tag is still on GitHub. The library's `main` is pushed. Its working tree has changes that are not the builder's: `AGENTS.md` and a new `docs/`.

**The stateless plugin package** is `../precis-static` (Reto: the name stays), two commits, no remote. Plugins `calc`, `time`, `random`, `chem` for any mcp-dispatch host, also listed under `reticula.plugins`; three how-to guides; 1549 tests at the last full run. Try it: `cd ../precis-static && uv run mcp-dispatch call get calc/eval "q=3 ft to m"`. Its `calc` walks an expression as a syntax tree and never calls `eval`; that interpreter has had no red-team pass of its own, and time and memory are not bounded.

**Not switched to PyPI yet.** Reticula and precis-static still take the library from `../mcp-dispatch` (`[tool.uv.sources]`). To do: require `mcp-dispatch>=0.1.1,<0.2` (the upper bound moves only when the library's interface changes), drop the path source, `uv lock`; for Reticula also pin the release in `deploy/requirements.txt` and run `scripts/check-wheel`.

**Reticula's working tree** holds 16 changed files that are not the builder's (tests, `AGENTS.md`, this file, `docs/archive/`). The full suite has not been run since they appeared; before them it was 3741 passed, 19 skipped.

**precis-mcp was not changed.** Its `calc` kind gives the expression to `sympy.sympify`, which is Python's `eval`, so an expression can run a shell command. Reto: do not fix it there; the calculator's place is precis-static. The worktree started for a fix is removed; one Docker volume is left, `precis-test-calc-no-eval_gate-cache`.

**Decided by Reto on 29 Nov.**

- Skills are found by meaning: the library embeds them with fastembed by default, with an opt-out. No custom embedder for now.
- `random/slug` mints random characters. The words-for-a-number code of precis (`handle_words`) was not copied; it would fit.

**Proposed by the builder, no word yet.**

- `path` stays `path` (not `p`): one word, trialled as it is, and a change breaks every example.
- `mcp-dispatch help` prints aligned tables for a person, with a flag for the exact text an assistant gets; the text for assistants stays compact.
- `calc` and `time` are split from one `__init__.py` each into modules; the plugin class stays in the package folder, because `skills/` is looked for beside it.

**Next, in this order.**

1. Skill search by meaning in the library: title, summary and each `answers` line embedded, ranked by the closest; word overlap as tie-breaker and when opted out. Open inside it: when the model is loaded (at start, or at the first search) and what happens when it cannot be (no network): the builder would load at the first search and fall back to words with a line that says so. The bar for naming a guide in a plain search becomes a similarity, chosen from paraphrase tests.
2. Terminal tables for `mcp-dispatch help`.
3. The file split of `calc` and `time`.
4. Reticula and precis-static on the published library.
5. A second red-team pass on calc's interpreter.

## Before this branch can be merged or deployed

- **`mcp-dispatch` is not on PyPI.** Reto, 29 Nov: leave it and work locally for now. The tag `v0.1.0` is pushed and published nothing: PyPI refused the publisher, because the pending publisher is bound to the environment `pypi` and the publish job named none. The fix is on `main` there (`e68bb86`), one commit after the tag. To publish, a tag has to be on a commit that has the fix: either `v0.1.0` is deleted and pushed again there (nothing was published under it, but it rewrites a pushed tag), or the version becomes 0.1.1.
- **Then here:** take `[tool.uv.sources]` out of `pyproject.toml`, set the requirement to `mcp-dispatch[mcp]>=0.1.0,<0.2`, `uv lock`, add the release with its hashes to `deploy/requirements.txt`, run `scripts/check-wheel`. Until then `uv sync --locked` in CI, `scripts/check-wheel` and the image cannot get the library, and this branch works only beside a checkout of it.
- **The version** is still `0.6.0.dev0`.
- Four pull requests of dependabot are open in `../mcp-dispatch` (versions of the actions).

## Waiting for a decision by Reto

One is left of the list of 28 Nov; the others are ruled or done and are in the archive and in `AGENTS.md` ("The tools").

12. **What `start` says about the how-to guides.** Today it lists up to eight with a line each (name and summary). As skills the how-tos are read far more often than as notes (the guide on sharing before 30 of 30 shares, against 11), which costs four calls a share. Reto, 29 Nov: the first thing an assistant sees is probably very short, with only a select set of guides. Under discussion.

## Not built

- **Core does not store what an action returns** (precis `me803106`). The shipped plugin writes through the lane handlers; until this exists a plugin has no clean way to store a new kind.
- **A result object.** Agreed in outline: an action returns one object with text, tables, a list of hints, warnings and, for a write, what to store; a bare string stays allowed. Hints are plain text naming the exact call. An error should be able to carry the same hints; `errors.py` takes one string today.
- **Tables** rendered in one place (TOON for MCP, text or CSV on a command line). Whether TOON reads better or costs fewer tokens than a markdown table is not measured.
- **The command line** makes one call a command (`mcp-dispatch call`). There is no shell that stays open, and no way to act for an account without the database URL and the key file.
- **Plugin tables and migrations.**
- **The kind check:** `kinds` on an action is shown in help; core does not check an id's kind against it (`me804046`).
- **One ranked search across packages** (`me802963`): packages answer one after the other, each under its name.
- **Skill search by meaning.** Skills are matched by word overlap. Proposed: the questions in a skill's header are each embedded on their own, the body is indexed for keywords only. This needs a way to hand the library an embedder.
- **Binary and typed content.** Everything in and out is text. MCP results can carry images, audio and embedded resources with a MIME type; arguments cannot. Structured JSON results stay off in `server.py`.
- **Contract version for plugins:** a plugin should say which version of the contract it was written for (precis does this with `plugin_api`).
- **In the trial kit:** a mock server made from the registry; sessions ended after their first call (the runner can); the other 40 scenarios of `docs/trials.md`; a grader for what the person was told; the supplied and paired conditions; a held-out set of scenarios; stopping a batch early; clients other than Claude Code.

## Not verified

- **The client's own prompt.** Every run of 29 Nov had the system prompt of a chat application. Round ten found that Haiku skips `start` most with the client's own prompt; that setting was not run on 0.6.0 (`--setting client` runs it).
- **Models other than Haiku 5.5 and Sonnet 5.5**, and Sonnet with 9 runs an arm on the gate.
- **The question about standing memory in a conversation about something else** (scenario 22): asked in 5 or 6 of 12 first conversations on 0.6.0. `docs/trials.md`, "Still open".
- **An upgrade with `docker compose` and the image of 0.6.0**, and with assistants connected. Tried: a database made and used by 0.5.0 as released, migrated and served by this tree outside Docker.
- **`mcp` 2.x.** With `mcp` 2.3.0 the glue does not load (`mcp.server.fastmcp` is gone). The requirement `mcp>=1.30,<2` is right, in the library and here; a port to 2.x is work of its own. The glue also reaches into a private part of the 1.x SDK (`mcp._tool_manager._tools`).
- **Which clients pass extra keys** beside `path` to a tool whose schema declares only `path` and `calls`. Works with the MCP Python SDK client and with Claude Code 2.1.326. Not tried with claude.ai, Codex or Kimi.
- **Whether `claude -p --max-turns 1` stops cleanly after the first tool call.** Reading the stream and ending the session is the safe way.
- **More than eight runs at a time.** No rate limit was met at eight.
- **The rule for argument names is not in the library's guide.** `../mcp-dispatch`'s guide for plugins says names are short where a short one is plain; it does not say that rarely used ones stay long. That checkout has changes of its own in progress and was not touched.
- **Carried over from the design notes of 27 Nov:** the token cost of short against long argument names; how clients treat tool results that look like tool calls.

A batch of trials uses Reto's Claude account. The batches of 29 Nov ran on his word with a cap of 25 USD and spent 24.11; a further batch needs his word again.

## Next steps

1. When Reto wants the library on PyPI: put a tag on a commit of `../mcp-dispatch` that has the fix, watch the run, then do the steps under "Then here" above.
2. Reto: confirm or change the builder's readings under "Waiting for a decision".
3. Release 0.6.0: the version, the upgrade note with `docker compose`, the merge of `path-tools`.
4. The gate with the client's own prompt, before or soon after the release.
5. The result object with hints and tables; then storing what an action returns.
6. Federation, after 0.6.0.
