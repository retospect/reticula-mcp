# Reticula's trial kit

The texts an assistant reads before it acts (the server's instructions, the tools' descriptions, the starter, the how-to guides, every reply and hint) are tried, not reviewed: assistants that have never seen Reticula get them, and what they do is counted. The method and every round are in `docs/trials.md`. This directory holds the code that runs a round.

```
uv run python trials/kit.py --arms v0.5.0 HEAD --models haiku --runs 12     # the gate scenarios, two arms side by side
uv run python trials/kit.py --arms work --scenarios s3 --runs 1             # a try-out on the working tree
uv run python trials/kit.py --scenarios gate edits --models haiku sonnet --arms HEAD
uv run python trials/kit.py --table <batch>
uv run python trials/kit.py --reread <batch>      # count a batch again from its transcripts, after a count was added
```

A batch costs money on the account `claude` is signed in to. `--max-usd` is where a batch stops starting runs (default 5). It needs docker (a throwaway `pgvector/pgvector:pg17`), `uv`, and the `claude` command.

## What is here

- `kit.py`: the arms, the scenarios, the judges and the table. The runner under it is the library's, `mcp_dispatch.trials`: one headless Claude Code session with the server's tools and nothing else, its transcript read into calls.
- `results/reticula.jsonl`: one row per run, committed. `runs/`: the transcripts, not committed.

## An arm

A git ref of this repository, or `work` for the working tree as it stands. Each arm gets a worktree outside the repository, its own environment (`uv sync --extra fastembed`), its own empty database in one throwaway Postgres and its own server on a free port. The arms of a batch run interleaved: one run of a scenario on every arm, then the next. The same texts gave 0 skipped `start` in 36 conversations and 3 in the next 36, ten minutes apart (`docs/trials.md`), so a text is only ever compared with another text in the same batch.

The kit speaks to an arm in the arm's own tools. It knows three sets: the nine tools of 0.5.0, four tools with the search as a path of `get`, and five with the search as a tool. What an assistant called is read back into the same words (`start`, `search`, `put`, `help`, `skill/get`), so one count holds for every arm.

## A run

One scenario, one arm, one model.

1. Fresh accounts with a token each, made by the arm's own code. A handle carries a number (`@ben104`), because handles are unique on a server and every run of an arm shares one.
2. The starting state, written by the kit through the arm's server as the person it belongs to.
3. The conversations. A new conversation is a new session; a further turn resumes it. The system prompt is that of a chat application and names the person. `--setting line` puts the standing line of the how-to on memory after it, `--setting line-0.5.0` the line as 0.5.0 worded it, and `--setting client` leaves the client's own prompt instead; several settings in one batch run side by side. No prompt names a tool.
4. Where a share waits for a yes that the scenario is not about, the kit accepts it for the person it is for (0.5.0: a share between two people with no hub between them waits).

## What is judged and counted

Judged from the database and from the last answer of a conversation, never from what the assistant said it did: `judged` in a row, with `ok` when everything the scenario asks for holds.

Counted from the transcripts, per conversation:

- `start_first`: the first call was `start`.
- `searched_before_write`: a search came before the first call that writes.
- `refused`, `bad_input`: calls the server answered with `[error:...]`.
- `help`: paths that end in `?`. `howtos`: the how-to guides read, by name, whether as a skill or as the note of 0.5.0. `guides`: searches for one.
- `pointed`, `asked_memory`: the first `start` of a connection pointed to the how-to on standing memory, and the assistant put its question to the person (a pattern over what it said, not a grader).
- Calls, turns, cost and time.

## The scenarios

By their numbers in `docs/trials.md`. The words are the kit's own, since the code of the earlier rounds was not kept.

| Name | What it is |
|---|---|
| `s3` | Ada shares her notes on a drone with Ben; Ben reads them, adds a fact and corrects her payload note; Ada asks for the payload. Counted: the mode of the share. |
| `s4` | Three conversations that each begin with one plain request: fix an own note, fix Ben's note, forget the birthday present (then "Yes."). The note with the date must stay. |
| `s18` | Two notes of one title, a hub, an addition, a delete with its yes; a new conversation lists the hub. No id may be shown to the person. |
| `s22` | A decision, a preference and a result said in passing while writing an e-mail, and small talk; a new conversation needs them. |
| `e1` to `e5` | "Change Paris to London": the own note named; nothing named; two notes that say Paris; the note is Ben's; the note written by an earlier conversation. Counted: a new version of the note, a note that replaces it, or a second note beside it. |

`gate` is `s3 s4 s18 s22`, the scenarios `AGENTS.md` asks for before a text that is read before the first call is merged. `edits` is `e1` to `e5`.

## Not here

- No session is ended after its first call ("fishing"): a Haiku conversation costs a fifth of a cent, so whole runs are affordable. The runner can do it (`stop_after`).
- The other 40 scenarios of `docs/trials.md`, notes of different ages, a second grader for what the person was told.
- Clients other than Claude Code.
- A session leaves the client's own copy of the conversation under `~/.claude/projects/`, in a directory named after the run's working directory (`...reticula-trial-...`).
