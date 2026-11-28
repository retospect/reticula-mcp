---
name: write-a-published-method
description: How to write or change an action of a Reticula plugin (a tagged method that the four tools expose), its docstring and its skills
---

# Write a published method

An action is a method of a `Plugin` subclass that an assistant can call through one of the four tools. Its help is generated from its signature and docstring (`src/reticula_mcp/dispatch/`), so the docstring is interface text, read by a model that has never seen the code.

1. **Tag it.** `@action(READ | CREATE | DESTROY | SHARE, kinds=[...])` from `reticula_mcp.dispatch`. The risk level decides the tool: `get`, `create`, `destroy`, `share`. The test for `DESTROY` and `SHARE` is "can it be undone", not "does it delete". `kinds` lists the kinds of node the action works on, as strings; leave it out for any. A method without the tag is internal and is never exposed.
2. **Shape.** `def name(self, call: Call, *, <arguments>) -> str`. `call` is added by the dispatcher (`call.conn`, `call.viewer`, `call.registry`) and is never documented. Every argument has a type hint; none may be called `path` or `calls`. An action handles one thing: for several, the caller sends `{"calls": [{...}, {...}]}` and the dispatcher runs each call on its own, so do not add list forms of your arguments for that. Return text. Never commit or roll back: the call is one transaction the dispatcher's caller owns. The plugin object holds no state between calls.
3. **Docstring, Google style, for the assistant.** First line: what the action does (100 characters at most). `Args:` one entry per argument, in signature order, each with an example value (`e.g. "3f9a2c"`); an argument is one JSON key. `Returns:` what comes back. `Example:` exactly one call in the form `<tool> {"path": "<package>/<action>", ...}`, path first.
   Names are short where a short one is plain, and there is one name per thing, with no aliases: `t` for the kind, `q` for what to look for, `hops` for link steps.
4. **Types live in the hints, not in the text.** Use `Literal[...]` for a fixed set of values: the help then lists them and the dispatcher refuses anything else.
5. **Internals go in a comment block below the docstring.** No table, module or file names in the docstring; the help never reads comments.
6. **Check it as the assistant would.** Run `uv run pytest tests/test_dispatch_docs.py`, then read what `"<package>/<action>?"` prints:
   `uv run python -c "from reticula_mcp.dispatch import build_registry; print(build_registry().help('reticula/put'))"`

## Search

A package does not publish a search action. It tags one method `@searches(kinds=[...])`: its part of the one search, the path `search`. A search with `t` set to one of those kinds comes to it; with no `kinds` it takes every kind no other package names. It takes `q` and whatever else it offers, and gets `t` only if it has that argument. Document it like an action; its example is `get {"path": "search", "t": "<kind>", "q": "..."}`.

## Skills

A skill is a markdown file in `skills/` beside the plugin's module; its first line is `# Title`. It says which paths to call, in which order and why, and holds no argument lists. Write every example call as `<tool> {json}`: the tests find each one and check it against the current signatures, and the help of an action names the skills that use it.

## A new plugin

List the class under the entry point group `reticula.plugins` in the package's `pyproject.toml`; the entry point's name is the first part of the path:

```toml
[project.entry-points."reticula.plugins"]
pcb = "reticula_pcb:Pcb"
```

The dispatcher finds it at start, reflects the tagged methods and loads the skills. There is no register call. Ruff's `D417` wants `call` documented; switch it off for the plugin's files, as `pyproject.toml` here does for `src/reticula_mcp/plugins/**`.

## Naming a call in a reply

A reply or an error's hint that suggests a follow-up call writes it as the assistant sends it, the tool and its JSON. In this repository `reticula_mcp.calls.call("link", ref=ref, to="<hub>")` does that for the shipped plugin's actions; a value in angle brackets is a blank to fill. Never write a call by hand in a string.

## Texts are trialled

The tools' descriptions and the instructions (`dispatch/mcp_tools.py`), the docstrings, the skills and the replies are read by an assistant before it acts. The rule of `AGENTS.md` holds for them: a change is trialled (`docs/trials.md`) before it is merged.
