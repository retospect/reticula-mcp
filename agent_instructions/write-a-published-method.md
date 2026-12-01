# Write a published method

For an assistant that writes or changes an action of a Reticula plugin: a tagged function or method that the tools expose, its docstring and its skills.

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

What stands before the `*` of an action is handed over by Reticula, by its name: `call` is the `Call` of `reticula_mcp.host`, `conn` its psycopg connection inside the one transaction of the call, `viewer` the `Account` that is calling. An action lists what it needs: `def name(conn, viewer, *, <arguments>) -> str` as the shipped handlers do, or `def name(self, call: Call, *, <arguments>) -> str` as a method of a plugin class. A test calls it with just that: `name(conn, me, text="...")`. The library's guide does not say this yet.

The actions of the shipped plugin are the lanes' handlers themselves, tagged where they are defined (`content/handlers.py`, `graph/handlers.py`, `search/handlers.py`); the plugin class names those modules. A docstring there is the help an assistant reads: internal notes are comments. Never commit or roll back: the server owns the transaction. To refuse a call, raise `ReticulaError(code, message, hint)` (`reticula_mcp.errors`) or the library's `DispatchError`; both reach the assistant as `[error:Code] message` with a `hint:` line.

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

A reply or an error's hint that suggests a follow-up call writes it as the assistant sends it, the tool and its JSON. `reticula_mcp.calls.call("link", ref=ref, to="<hub>")` does that for the shipped plugin's actions, and `calls.call("search", q="dog")` gives `search {"q": "dog"}`; a value in angle brackets is a blank to fill. The tool is read off the action's tag, which loads the plugin: name a call inside a function, not in a constant of a module. Never write a call by hand in a string: a test fails any string in the code that names a call in the old form.

## Skills

The how-to guides of the shipped plugin are in `src/reticula_mcp/plugins/reticula/skills/`. `start` lists each by its name and its `summary` line, so a summary says when the guide is for, not what to do: a line that read "before sharing with them" was read before every share. The guide on standing memory is pointed to by the first `start` of a connection and is not listed. Nothing is generated from a guide: after a change, run the check.

## Calling an action from a shell

`RETICULA_AS=me@example.com uv run mcp-dispatch call create reticula/put text="..."` makes the call an assistant would make, as that account, in a transaction of its own (`host.shell`). It needs `RETICULA_DATABASE_URL` and `RETICULA_KEY_FILE`.

## The paths and their arguments

No file pins them. What an action takes is what its signature says, and the scenario tests that call it say what holds. A change to an argument's name, type or default changes what every assistant sends: do it only when it is meant, and say so to the coordinator (`AGENTS.md`, "Frozen list").

## Texts are trialled

The tools' descriptions and the instructions (`host.py`), the docstrings, the skills and the replies are read by an assistant before it acts. The rule of `AGENTS.md` holds for them: a change is trialled before it is merged, beside the text it replaces, with `trials/kit.py` (`trials/README.md`; the record is `docs/trials.md`). A batch runs on Reto's Claude account and needs his word.
