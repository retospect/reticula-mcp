# Write a published method

For an assistant that writes or changes an action of a Reticula plugin: a tagged method that the tools expose, its docstring and its skills.

Reticula's five tools are those of the library `mcp-dispatch`. Read its guide first; it says how a plugin, an action, its docstring, the search and a skill are written:

```
uv run mcp-dispatch guide
```

and do not stop before the check prints `ok`:

```
uv run mcp-dispatch check
```

What follows is what Reticula adds to that guide.

## What an action gets as `call`

`def name(self, call: Call, *, <arguments>) -> str` with `Call` from `reticula_mcp.host`: `call.conn` is a psycopg connection inside the one transaction of the call, `call.viewer` the `Account` that is calling. Never commit or roll back: the server owns the transaction. To refuse a call, raise `ReticulaError(code, message, hint)` (`reticula_mcp.errors`) or the library's `DispatchError`; both reach the assistant as `[error:Code] message` with a `hint:` line.

## The entry point

A Reticula plugin is listed under the group `reticula.plugins`, not the library's default:

```toml
[project.entry-points."reticula.plugins"]
pcb = "reticula_pcb:Pcb"
```

A plugin that cannot be loaded, or that is tagged for a tool Reticula does not have, stops the server from starting.

## Names

Short where a short one is plain, one name per thing, no aliases: `t` for the kind, `q` for what to look for, `hops` for link steps (Reto, 27 Nov 2026).

## Naming a call in a reply

A reply or an error's hint that suggests a follow-up call writes it as the assistant sends it, the tool and its JSON. `reticula_mcp.calls.call("link", ref=ref, to="<hub>")` does that for the shipped plugin's actions, and `calls.call("search", q="dog")` gives `search {"q": "dog"}`; a value in angle brackets is a blank to fill. Never write a call by hand in a string: a test fails any string in the code that names a call in the old form.

## The contract

The tools, the paths and their arguments are pinned in `tests/contract/`. `uv run python scripts/gen_contract.py` writes both files again; do it only for a change that is meant, and say so to the coordinator (`AGENTS.md`, "Frozen list").

## Texts are trialled

The tools' descriptions and the instructions (`host.py`), the docstrings, the skills and the replies are read by an assistant before it acts. The rule of `AGENTS.md` holds for them: a change is trialled (`docs/trials.md`) before it is merged.
