"""The ``reticula`` package: notes, hubs and the account, as actions.

Each action is a thin wrapper over a handler of the graph, search or content
lane, looked up when it is called. The docstrings are what an assistant reads
(``reticula/<action>?``); see ``uv run mcp-dispatch guide`` and
``agent_instructions/write-a-published-method.md``.
"""

from __future__ import annotations

from typing import Literal

from mcp_dispatch import (
    CREATE,
    DESTROY,
    GET,
    SHARE,
    Plugin,
    action,
    searches,
)

from reticula_mcp.content import handlers as content_handlers
from reticula_mcp.graph import handlers as graph_handlers
from reticula_mcp.host import Call
from reticula_mcp.search import handlers as search_handlers

Preset = Literal["group", "moderated", "personal"]


class Reticula(Plugin):
    """Notes and hubs: the person's long-term memory, and the hubs they share."""

    @action(GET)
    def start(self, call: Call) -> str:
        """Begin here in every new conversation: who you are and how to work.

        Returns:
            The account, the starter instruction, the hubs you can use and the
            shares that wait for an answer.

        Example:
            get {"path": "reticula/start"}
        """
        return content_handlers.start(call.conn, call.viewer)

    @action(GET)
    def profile(self, call: Call) -> str:
        """Show the account: handle, person ID, hubs and settings.

        Returns:
            The profile, and for each setting the call that changes it.

        Example:
            get {"path": "reticula/profile"}
        """
        return content_handlers.profile(call.conn, call.viewer)

    @action(CREATE)
    def rename(self, call: Call, *, handle: str) -> str:
        """Change the account's handle. The person ID and every note keep their ids.

        Args:
            handle: The new handle, 3-32 characters of a-z 0-9 _ -, e.g. "reto".

        Returns:
            The old and the new handle. Handles are unique on this instance.

        Example:
            create {"path": "reticula/rename", "handle": "reto"}
        """
        return content_handlers.profile(call.conn, call.viewer, handle=handle)

    @searches()
    def search(
        self,
        call: Call,
        *,
        q: str,
        hub: str | None = None,
        t: str | None = None,
        limit: int = 10,
        include_superseded: bool = False,
        since: str | None = None,
    ) -> str:
        """Search every note and hub you may read, in one ranked list.

        Notes, hubs, papers and instructions, matched by keyword and by
        meaning. Search before answering from memory and before writing.

        Args:
            q: What to look for, in plain words, e.g. "labrador exercise".
                Leave it empty together with `t` or `hub` to list what is there.
            hub: Only inside this hub and the hubs under it, e.g. "9ab6128c".
            t: Only this kind: note, hub, paper, instruction, debug or person,
                e.g. "hub". Left out: every kind in one list.
            limit: Maximum results, e.g. 5.
            include_superseded: Also return notes that a newer note replaced, e.g. true.
            since: Only what was written or changed since then: "7d", "36h", "2w"
                or a date, e.g. "2026-11-20".

        Returns:
            One line per result: a short excerpt, the kind, the hub and an id
            for `reticula/get`.

        Example:
            search {"q": "labrador exercise", "limit": 5}
        """
        return search_handlers.search(
            call.conn,
            call.viewer,
            query=q,
            hub=hub,
            kind=t,
            limit=limit,
            include_superseded=include_superseded,
            since=since,
        )

    @action(GET)
    def get(self, call: Call, *, ref: str, history: bool = False, hops: int = 1) -> str:
        """Read a note or hub, with its surroundings.

        A note shows its text, tags, hubs and links; a hub shows its newest
        members first. A deleted note answers with its id only.

        Args:
            ref: The note or hub: its id or the last 6+ characters of it,
                e.g. "3f9a2c". Up to 10, separated by spaces.
            history: Also show earlier versions and replaced notes, e.g. true.
            hops: How many link steps around the note to show, e.g. 2.

        Returns:
            The note or hub as text, with the ids of what it links to.

        Example:
            get {"path": "reticula/get", "ref": "3f9a2c"}
        """
        return search_handlers.get(
            call.conn, call.viewer, ref=ref, history=history, depth=hops
        )

    @action(GET, kinds=["hub"])
    def access(self, call: Call, *, hub: str) -> str:
        """List who has access to a hub, and in which mode.

        Args:
            hub: The hub: its id or the last 6+ characters of it, e.g. "9ab6128c".

        Returns:
            One line per person with access. Nothing is changed.

        Example:
            get {"path": "reticula/access", "hub": "9ab6128c"}
        """
        return graph_handlers.share(call.conn, call.viewer, hub=hub, person=None)

    @action(CREATE)
    def put(
        self,
        call: Call,
        *,
        text: str = "",
        t: str = "note",
        hub: str | None = None,
        title: str | None = None,
        tags: list[str] | None = None,
        private: bool = False,
        supersedes: list[str] | None = None,
        ext_id: str | None = None,
        anchor: str | None = None,
        preset: Preset | None = None,
        model: str | None = None,
    ) -> str:
        """Write a new note, hub or paper stub and return its id.

        A note outside a hub is readable only by its author; in a hub, by the
        hub's members at once. To correct someone else's note, write your own
        with `supersedes` in the same hub.

        Args:
            text: The note itself: one idea, self-contained, e.g. "Mira walks
                the dog at 7". For a hub: what it is for.
            t: The kind: note, hub, paper, instruction or debug, e.g. "hub".
            hub: The hub to file it under, e.g. "9ab6128c".
            title: A short title, e.g. "Dog walking times".
            tags: Free-form tags, e.g. ["dog", "routine"].
            private: Only when the person asks to hide the note from a hub's
                members, e.g. true.
            supersedes: Ids of the notes this one replaces, e.g. ["3f9a2c"].
                They stay readable by id.
            ext_id: The paper a note is about, or the stub's own identity,
                e.g. "doi:10.1000/x" or "arxiv:2401.00001".
            anchor: For a note about a paper: the first words of the passage,
                e.g. "We observe a sharp".
            preset: For a hub: who may add and invite, e.g. "moderated".
                Unset means group: members read and add, any member invites.
            model: The model writing this, for debug notes, e.g. "haiku".

        Returns:
            The id of what was written, and where it was filed.

        Example:
            create {"path": "reticula/put", "text": "Mira walks the dog at 7", "title": "Dog walking times"}
        """
        return graph_handlers.put(
            call.conn,
            call.viewer,
            text=text,
            kind=t,
            hub=hub,
            title=title,
            tags=tags,
            private=private,
            supersedes=supersedes,
            ext_id=ext_id,
            anchor=anchor,
            preset=preset,
            model=model,
        )

    @action(CREATE)
    def edit(
        self,
        call: Call,
        *,
        ref: str,
        text: str | None = None,
        title: str | None = None,
        tags: list[str] | None = None,
        private: bool | None = None,
        preset: Preset | None = None,
    ) -> str:
        """Write a new version of one of your own notes; its id stays the same.

        Earlier versions stay readable (`reticula/get` with `history`). What is
        left out is kept as it was.

        Args:
            ref: Your note or hub, e.g. "3f9a2c". "settings" changes a setting
                of the account, as `reticula/profile` lists them.
            text: The new text, e.g. "Mira walks the dog at 8".
            title: The new title, e.g. "Dog walking times".
            tags: The new list of tags, e.g. ["dog"].
            private: Hide it from a hub's members (true) or show it again (false).
            preset: For a hub you administer: switch who may add and invite,
                e.g. "personal".

        Returns:
            The id and what changed.

        Example:
            create {"path": "reticula/edit", "ref": "3f9a2c", "text": "Mira walks the dog at 8"}
        """
        return graph_handlers.edit(
            call.conn,
            call.viewer,
            ref=ref,
            text=text,
            title=title,
            tags=tags,
            private=private,
            preset=preset,
        )

    @action(CREATE)
    def link(
        self,
        call: Call,
        *,
        ref: str,
        to: str,
        rel: str = "part-of",
        remove: bool = False,
    ) -> str:
        """Connect two notes, or file a note under a hub.

        Args:
            ref: The note to link from, e.g. "3f9a2c".
            to: The hub or note to link to, e.g. "9ab6128c".
            rel: The relation: part-of files `ref` under the hub `to`;
                supersedes or another relation is added to your own note,
                e.g. "supersedes".
            remove: Take the note out of the hub again, e.g. true.

        Returns:
            What is now linked, or what was taken out.

        Example:
            create {"path": "reticula/link", "ref": "3f9a2c", "to": "9ab6128c"}
        """
        return graph_handlers.link(
            call.conn, call.viewer, ref=ref, to=to, rel=rel, remove=remove
        )

    @action(DESTROY)
    def delete(self, call: Call, *, ref: str) -> str:
        """Delete one of your own notes, in two calls. It cannot be undone.

        The first call deletes nothing: it says what would be deleted and gives
        the `ref` that confirms it. Read the note first, delete only what the
        person named, and tell them what you deleted and what you kept.

        Args:
            ref: Your note, e.g. "3f9a2c"; to confirm, the ref the first call
                gave, e.g. "3f9a2c:yes-1a2b".

        Returns:
            First what would be deleted; after the confirming call, what was.
            The id stays and answers as deleted, with no content.

        Example:
            destroy {"path": "reticula/delete", "ref": "3f9a2c"}
        """
        return graph_handlers.delete(call.conn, call.viewer, ref=ref)

    @action(SHARE, kinds=["hub"])
    def share(
        self,
        call: Call,
        *,
        hub: str,
        person: str | None = None,
        mode: Literal["add", "read", "none"] = "add",
    ) -> str:
        """Give a person access to a hub, change it, or take it away.

        Access to a hub covers the hubs under it. What a person has read
        cannot be taken back.

        Args:
            hub: The hub, e.g. "9ab6128c".
            person: Who: a handle or a person ID, e.g. "@mira". Left out, the
                call only lists who has access, as `reticula/access` does.
            mode: add: they read and add notes; read: only when the person asks
                for read-only; none: take the access away, or leave the hub.

        Returns:
            Who now has which access, or that the share waits for their yes.

        Example:
            share {"path": "reticula/share", "hub": "9ab6128c", "person": "@mira"}
        """
        return graph_handlers.share(
            call.conn, call.viewer, hub=hub, person=person, mode=mode
        )
