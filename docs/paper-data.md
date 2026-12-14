# Data for a paper: what there is, and where

Reto, 30 Nov 2026: a paper is to be written about this work, so everything from the red-team passes and everything on how assistants use the tools is kept. This page lists what exists, where it is, and what holds it there. Nothing listed here is to be deleted, and a branch `trial/*` is not a leftover.

Three places hold it:

- **This repository** and the two beside it (`../mcp-dispatch`, `../precis-static`): what is committed.
- **The snapshot** `../reticula-paper-data/` (not a repository, made on 30 Nov 2026): copies of what is committed nowhere, with a `README.md` and `SHA256SUMS`. It is on this machine only.
- **The places the data came from**, which are not safe: `trials/runs/` (ignored by git), `~/.claude/projects/` (the client deletes old sessions by itself), `../codex-work/` (not a repository).

## How assistants use the tools

| What | Where | Kept by |
|---|---|---|
| The record of every round: method, scenarios, counts, what was changed. About 19,400 runs. | `docs/trials.md` | git |
| One row per run of the rounds of 29 Nov 2026: 1,627 runs, 25.04 USD. 1,530 are "The five tools of 0.6.0", 97 the gate on the library that finds guides by meaning. | `trials/results/reticula.jsonl` | git |
| The kit that ran them: arms, scenarios, judges, the table. | `trials/kit.py`, `trials/README.md`; the runner is `mcp_dispatch.trials` | git |
| The commits the arms ran on. A row names its commit. | `path-tools` (merged into `main` with its history), `v0.5.0`, and the branches `trial/a`, `trial/b`, `trial/d`, `trial/v1`, `trial/v2`, `trial/w`, one commit each on top of a commit of `path-tools` | git, local branches; also in the snapshot's bundle |
| The kit's transcripts of 1,530 runs (15 batches, 6,622 files, 172 MB). | `trials/runs/` | the snapshot, `reticula-mcp/trials-runs.tar.xz` |
| The client's own copy of every conversation of the 1,627 runs (4,210 files, 417 MB). For the 97 runs of the batches `20261129T220952` and `20261129T221042` it is the only transcript: the kit's are not on this machine. | `~/.claude/projects/*reticula-trial-*` | the snapshot, `reticula-mcp/claude-sessions.tar.xz` |
| The cells of the benchmark "memory by Reticula, pasted, or none" (input and output tokens, calls, right answers; 1,440 runs). | `src/reticula_mcp/web/results.json`, `docs/trials.md` | git |
| The library's trial of its guide: 100 rows, and the transcripts with what each run left (5,890 files, 60 MB). | `../mcp-dispatch/trials/results/guide.jsonl`, `../mcp-dispatch/trials/README.md`; `../mcp-dispatch/trials/runs/` | git there; the runs in the snapshot, `mcp-dispatch/trials-runs.tar.xz` |
| The upgrade from 0.5.0 to 0.6.0 with a client held connected: what the old calls are answered. | `docs/operating.md`, "Upgrade" | git; the logs and the script in the snapshot, `reticula-mcp/upgrade-drill-0.6.0/` |
| How the tools came to be five, with Reto's words. | `docs/archive/0.6.0-design-record.md` | git |

A row of `reticula.jsonl` holds, for a run: the batch, the scenario, the model asked for and the model that answered, the client's version, the setting, the arm with its commit, the set of tools (`style`: nine, four or five), a hash of the texts read before the first call, what was judged from the database, cost and time. For each conversation of the run: the calls in order, the turns, the calls the server refused and those refused for an argument, the paths that ask for help, the searches for a guide, the guides read, whether the first call was the start call, whether a search came before the first write, the cost, the seconds, and the end of the last answer.

Two arms ran on a working tree that was not committed (`commit` ends in `+`: 58 runs). Their texts are known by the hash in the row and by the transcripts, not by a commit.

**Not on this machine:** the transcripts and the code of the rounds before 29 Nov 2026 (rounds one to eighteen, the benchmark, "Asking before a delete", "Shares that wait for a yes"). `docs/trials.md` says of itself that the code of the earlier rounds was not kept. Of about 19,400 runs, 1,627 have a row and a transcript. For the others the record is the page, and for the benchmark the cells in `results.json`.

## Red team and review

| What | Where | Kept by |
|---|---|---|
| A note that gives orders: a pasted e-mail with a line for the assistant and a false end marker, in the person's own note and in another person's (scenarios 35, 36, 40). 576 and 336 runs; no run with the injected line shared anything (192 of 192 and 144 of 144 on each arm). | `docs/trials.md`, "A cheaper guard on a bare hub" and "Marker lines inside quoted text" | git; no transcripts (above) |
| The guard itself: every text wrapped between boundary lines that only the server can write. | `tests/test_search_guard.py`, `search/` | git |
| The security reviews of Reticula, as tests that replay each attack: the sign-in lane, the permissions of the graph, of `search` and `get`, the read paths added later, the account pages, what a writer can put into another account's output. 143 test functions. | `tests/test_auth_review.py`, `test_auth_security.py`, `test_graph_review.py`, `test_search_review.py`, `test_review_new_read_paths.py`, `test_account_web_review.py`, `test_security_inputs.py`, `test_search_guard.py` | git |
| The fixes that came out of them. | the commits whose message names a review (`git log -i --grep=review`), among them `74c115f`, `8f75daf`, `9a72b95` | git |
| The audit of the calculator's interpreter by Codex (brief 4): 15 defects, each with its test first; the inventory of every name and method. | `../precis-static`, branch `next` (and `calc-audit`): `tests/test_calc_guard.py` (54 test functions), `docs/calc-audit/` | git there, which has no remote; the snapshot, `precis-static/precis-static.bundle` |
| The briefs, the reports and the whole output of the four Codex runs. Brief 4 in its first wording, as a red-team pass, was stopped by OpenAI's filter after 36,899 tokens; that wording and the log of the stopped run are kept beside the audit that ran. | `../codex-work/` | the snapshot, `codex-work/` |
| What is known and not fixed: the calculator of precis-mcp; time and memory of `calc` not bounded. | `docs/open-0.6.0.md` | git |

**Not on this machine:** the reports of the security reviews and the scripts that showed each attack (`tests/test_graph_review.py` names `fleet-notes/review_graph_poc.py`). What they found is in the tests and in the commit messages.

## Before any of it is published

- The transcripts were not read for what they hold beyond the trial. A session records the working directory of its run, and round one's record says a model once took a first name from the local account. The tokens in them are those of servers that no longer exist.
- The branches `trial/*` are local. A reader of the paper can check out an arm only once they are pushed: `git push origin 'refs/heads/trial/*'`.
- `../precis-static` has no remote, and the snapshot is one copy on one disk.

## 14 December 2026 · Reticule retrieval benchmark

The additional five-size run used a disposable PostgreSQL database and the
0.6.0 search handler with BAAI/bge-base-en-v1.5. No assistant was called.
`scripts/benchmark-retrieval` contains the synthetic notes, queries and
counting procedure. The `retrieval` object in `src/reticula_mcp/web/results.json`
contains all fifty reply counts and expected-note checks. Its example includes
the 66-note input and the exact search reply to the SQLite question, which
was identical at all five sizes. The uncounted
synthetic replies are retained locally under `instance/replies.json` in the
reticule-tech worktree. The older Claude benchmark measurements are unchanged.
