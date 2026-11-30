---
title: Organise notes into hubs
summary: create hubs, file and move notes, put a hub inside another, merge notes that say one thing
answers:
  - where should this note go?
  - how do I create a hub?
  - how do I move a note to another hub?
  - how do I put a hub inside another hub?
  - how do I tidy up notes that pile up?
---

# How to organise notes into hubs

Use this when notes pile up, or when the person asks where something should go.

- A hub is a note of kind `hub`. Create one with `create {"path": "reticula/put", "t": "hub", "title": "<name>", "text": "<what belongs here>", "preset": "group"}`. Presets: `group` (members read and add), `moderated` (members read and add, only the owner invites), `personal` (only you add, others read).
- Make one hub per project or topic the person returns to. Do not make a hub for fewer than about five notes. Leave those unfiled.
- File a note under a hub when you write it: `create {"path": "reticula/put", "text": "<the note>", "hub": "<hub>"}`. File an older note with `create {"path": "reticula/link", "ref": "<note>", "to": "<hub>"}`.
- Move a note: link it to the new hub, then `create {"path": "reticula/link", "ref": "<note>", "to": "<old hub>", "remove": true}`.
- A hub can sit inside another hub: `create {"path": "reticula/link", "ref": "<child hub>", "to": "<parent hub>"}`. Access to the parent covers the child. A hub cannot end up inside itself.
- Use `tags` for properties that cut across hubs, such as `todo` or `decision`. Use hubs for subjects.
- When several notes say one thing, write one broader note with `"supersedes": ["<ref>", "<ref>"]` and file it under the same hub. Do not delete the old ones.
- Read a hub with `get {"path": "reticula/get", "ref": "<hub>"}`. It shows the newest members first.

When you reorganise, tell the person what you moved. Do not move notes out of a hub that someone else owns.
