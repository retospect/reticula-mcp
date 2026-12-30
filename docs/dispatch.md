# Reticule on mcp-dispatch

See [pyproject.toml](../pyproject.toml) for the supported range and
[uv.lock](../uv.lock) for the resolved dependency. The server uses the same five tools,
the same `reticula/` paths and the same PostgreSQL schema. Existing clients
keep their URL, credentials and arguments. No data migration is needed.

## What a client can rely on

The HTTP response contains text and an ordered `structuredContent.items`
array. Read the status of each item. The server can return a successful note
whose text happens to begin with `[error:`. A single read keeps its original
text. Single confirmed writes, retryable refusals, uncertain writes, and
batches preserve their decision, receipt, and retry lines in the text
alongside `structuredContent.items`.

| Status | Meaning | What to do |
| --- | --- | --- |
| `read` | Read or help completed | Use the result. |
| `committed` | The write transaction completed | Keep the result and receipt. |
| `refused` | Validation or policy rejected this item | Follow its hint. Reread on conflict. |
| `failed` | Execution failed without confirming an effect | Check the error before trying again. |
| `unknown` | The server lost confirmation of a possible write | Check the stored state before retrying. |
| `unstarted` | The native dispatcher skipped this write | Check the other items first. |

A receipt acknowledges one completed transaction. It cannot deduplicate a
retry. The first call to delete still returns a preview. Its transaction
completing does **not** mean the note was erased. The confirmation call and
the person's consent are still required.

### Example with three writes

Suppose a client adds a note, tries to edit a missing note, then adds a
second note. The tools mounted on Reticule's MCP endpoint keep the service's
independent calls. They return `committed`, `refused`, `committed`. The two
successful writes have different receipts. A malformed outer envelope or a
batch of more than 20 items is rejected before any action runs.

The upstream `mcp-dispatch call` operator CLI and `Dispatch.execute` apply
the library's native batch policy. The same example gives `committed`,
`refused`, `unstarted`. If a malformed item fails preflight, every write
stays unstarted. Never retry a whole batch just because the command exited
with a failure.

## Host integration

Each request gets a fresh `Host` mounted via `Dispatch.mount_with` with
`MountOptions(example_path=EXAMPLE_PATH, write_batch="independent", single_text=True, direct_call_result="content", max_concurrent_batches=16)`.
Authentication comes from the current MCP context. The server checks the
account, permissions, locks, limits and activity separately inside each call.
Successful text carries a private type marker through the transaction
boundary. Only the server's own error envelope is decoded as an error.

Both the request factory and the per-item executor are native `async def`
callbacks, so dispatch does not occupy extra AnyIO worker threads for
orchestration and concurrent calls complete cleanly even on a 1-worker pool.
`direct_call_result="content"` preserves the in-process FastMCP content-block
interface alongside the wire MCP protocol. Exercise both interfaces when
upgrading either dependency.

## Read-only note templates

The Reticule plugin declares a dedicated `files/` directory using
`PackageFiles`. A package file is a shared default. The assistant can
read a blank template, fill in a working copy and save that copy as a
normal note. A person's answers belong in their own memory.

| Template | When to use it |
| --- | --- |
| `reticula/templates/open-questions.md` | Leave questions after a coding session, record answers during a walk and bring decisions back to the next session. |
| `reticula/templates/decision.md` | Record a choice, its evidence, alternatives and the circumstances that would change it. |

The package directory is available through `host.installed().registry.files`.
The separate MCP reader is opt-in. The integration test mounts it on an
isolated host over the existing `get` tool. It adds the `package-file/get`
path and the upstream `find-package-files` guide. The default server keeps
its pinned paths and six guides.

```sh
scripts/test -q tests/test_dispatch_files.py
```

On a host with the reader enabled, these calls list the available templates
and read the original text of one.

```text
get {"path":"package-file/get","id":"reticula"}
get {"path":"package-file/get","id":"reticula/templates/open-questions.md"}
```

The templates stay out of topic search. No publication job or database
index is needed. Keep this directory limited to public defaults. The
signed starter, skill guides, website assets and users' notes each retain
their own loading and access rules.

## Check a checkout

Run these commands from the repository root with Docker available.

```sh
uv sync --locked
uv run mcp-dispatch check
scripts/test -q
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv build
scripts/check-wheel
```

The tests compare both public schema snapshots independently of the library.
The installed workflow cases in `tests/test_dispatch_workflows.py` use a
fresh database per case. The real MCP tests cover concurrent callers,
post-commit failures, independent writes, account isolation and activity.
After a skill edit, run `uv run python scripts/gen_skill_index.py` to refresh
the compatibility index. Dispatch discovers skills from the Markdown headers.

## Package standard

Use `uv run mcp-dispatch check package --base 5e506d1` for the first
comparison. The layer list covers every source module. The standard's
legacy list records 36 existing files with size or import issues and the
existing package size. The host is outside that list. A comparison checks
for growth and new issues even in listed files. Remove each entry when its
last issue is fixed.

The distribution check is separate from the host check. Completing it needs
an explicit export list in the package initializer, the `py.typed` marker
and the standard's exact `tests/test_standard.py`. The installed measurement
runner also creates a clean environment. Verify how it will receive a
disposable PostgreSQL service before using its results as a release gate.
The normal `scripts/test` harness supplies that service today.
