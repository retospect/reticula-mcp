"""The actions put, edit, link, delete, share and access. OWNED BY the graph lane.

Thin wrappers over :mod:`reticula_mcp.graph.api`: resolve references, check the
caller's rights for a helpful error, call the API, format a short answer.
Each is the action itself (see ``content/handlers.py``): its signature is
what an assistant sends and its docstring what an assistant reads.
"""

from __future__ import annotations

from typing import Any, Literal, cast

from mcp_dispatch import CREATE, DESTROY, GET, SHARE, action

from reticula_mcp import accounts, settings
from reticula_mcp import public as public_page
from reticula_mcp.accounts import Account, get_account_by_person_id
from reticula_mcp.calls import call as tool_call
from reticula_mcp.db.pool import Conn
from reticula_mcp.errors import (
    BAD_INPUT,
    FORBIDDEN,
    NOT_FOUND,
    ReticulaError,
)
from reticula_mcp.graph import access as grants
from reticula_mcp.graph import api
from reticula_mcp.graph.materialize import PUBLIC
from reticula_mcp.permissions import can_read, readable_nodes_sql
from reticula_mcp.resolve import resolve_person, resolve_ref
from reticula_mcp.search import index, render

Row = dict[str, Any]
#: who may add and invite in a hub, as `put` and `edit` take it
Preset = Literal["group", "moderated", "personal"]
#: the access `share` gives
Mode = Literal["add", "read", "none"]

# Tool-level hub presets -> payload members (None removes the member).
PRESETS: dict[str, dict[str, Any]] = {
    "group": {"preset": "group", "invite": "members"},
    "moderated": {"preset": "group", "invite": "admins"},
    "personal": {"preset": "personal", "invite": None},
}


#: Set on a hub found by its full address that the caller may add to but not
#: read (``accept: anyone``): its title is not shown to them.
_UNREAD = "_unreadable"


def _name(row: Row) -> str:
    """A note or hub as the replies name it: the short id that search and get
    print at the start of a line, the title (or first line) as one quoted line,
    then the full address in brackets."""
    ref = render.short_ref(row["address"])
    if row.get(_UNREAD):
        return f"{ref} ({row['address']})"
    return f"{ref} {render.quote(render.label(row))} ({row['address']})"


def _preset_payload(preset: str) -> dict[str, Any]:
    key = preset.strip().lower()
    if key not in PRESETS:
        raise ReticulaError(
            BAD_INPUT,
            f"unknown preset {preset!r}",
            hint="use group, moderated or personal",
        )
    return dict(PRESETS[key])


def _resolve_hub(conn: Conn, viewer: Account, ref: str, *, adding: bool) -> Row:
    """A readable hub; when ``adding`` also a hub that accepts adds from anyone
    (found by its full address although the caller cannot read it)."""
    try:
        row = resolve_ref(conn, viewer, ref)
    except ReticulaError as exc:
        if adding and exc.code == NOT_FOUND and ref.strip().startswith("ret:"):
            open_hub = conn.execute(
                "SELECT * FROM node WHERE address = %s AND kind = 'hub'"
                " AND tombstoned_at IS NULL AND audience = 'hub'"
                " AND payload->>'accept' = 'anyone'",
                (ref.strip(),),
            ).fetchone()
            if open_hub is not None:
                return {**open_hub, _UNREAD: True}
        raise
    if row["kind"] != "hub":
        raise ReticulaError(
            BAD_INPUT,
            f"{row['address']} is a {row['kind']}, not a hub",
            hint=f"create hubs with {tool_call('put', t='hub', title='...')}",
        )
    return row


def find_debug_hub(conn: Conn) -> Row | None:
    """The instance debug hub: authored by the system account, tagged
    ``slug:hub-debug``. Ordinary accounts cannot read it, so it is found by SQL."""
    return conn.execute(
        "SELECT n.* FROM node n JOIN account a ON a.person_id = n.author"
        " WHERE a.status = 'system' AND n.kind = 'hub'"
        " AND n.tombstoned_at IS NULL AND 'slug:hub-debug' = ANY(n.tags)"
        " ORDER BY n.id LIMIT 1"
    ).fetchone()


def _is_instructions_hub(conn: Conn, hub: Row) -> bool:
    """The instance's instructions hub: authored by the system account and
    tagged ``slug:hub-instructions`` (an imposter's hub with the tag is not)."""
    if "slug:hub-instructions" not in (hub.get("tags") or []):
        return False
    row = conn.execute(
        "SELECT 1 FROM account WHERE person_id = %s AND status = 'system'",
        (hub["author"],),
    ).fetchone()
    return row is not None


def _require_can_add(conn: Conn, viewer: Account, hub: Row) -> None:
    if grants.can_add_person(conn, viewer.person_id, hub["id"]):
        return
    raise ReticulaError(
        FORBIDDEN,
        f"you can read {hub['address']} but not add to it",
        hint="ask the hub's admin or a member who can add for add access",
    )


def _hubs_of_superseded(conn: Conn, viewer: Account, node: Row) -> list[Row]:
    """Hubs the notes ``node`` supersedes are filed in, that the viewer can read
    and add to."""
    addresses = [
        a for a in (node["payload"] or {}).get("supersedes", []) if isinstance(a, str)
    ]
    rows = conn.execute(
        "SELECT DISTINCT h.id, h.address FROM node old"
        " JOIN membership m ON m.node_id = old.id AND NOT m.withdrawn"
        " JOIN node h ON h.id = m.hub_node_id"
        " WHERE old.address = ANY(%s) AND h.kind = 'hub' AND h.tombstoned_at IS NULL"
        f" AND h.id IN ({readable_nodes_sql('%s')}) ORDER BY h.id",
        (addresses, viewer.id),
    ).fetchall()
    return [r for r in rows if grants.can_add_person(conn, viewer.person_id, r["id"])]


def _too_long(row: Row) -> str:
    """A last reply line when the note is longer than search by meaning reads
    (title line included, as search.index.node_text joins them); else empty."""
    title, text = row.get("title"), row.get("text") or ""
    size = len(f"{title}\n{text}") if title else len(text)
    reads = index.model_reads_chars()
    if size <= reads:
        return ""
    return (
        f"\nthis {row['kind']} is {size:,} characters; search by meaning reads only"
        f" about the first {reads:,}. Split it into notes of one idea each and"
        " link them (derived-from or related-to)."
    )


def _paper_next(node: Row, ext_id: str | None) -> str:
    """The hint for writing notes about a paper, with its real identifier."""
    ident = node.get("ext_key") or ext_id or "<the same id>"
    about = tool_call(
        "put", text="...", ext_id=ident, anchor="<first words of the passage>"
    )
    return f"write notes about it with {about}"


@action(CREATE)
def put(
    conn: Conn,
    viewer: Account,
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
    kind = (t or "note").strip().lower()
    extra: dict[str, Any] | None = None
    if kind == "hub":
        extra = _preset_payload(preset or "group")
    elif preset is not None:
        raise ReticulaError(BAD_INPUT, "preset only applies to kind='hub'")
    hub_row: Row | None = None
    debug_unfiled = False
    if hub is not None:
        hub_row = _resolve_hub(conn, viewer, hub, adding=True)
        _require_can_add(conn, viewer, hub_row)
    elif kind == "debug":
        hub_row = find_debug_hub(conn)
        debug_unfiled = hub_row is None
    node = api.create_atom(
        conn,
        viewer,
        kind=kind,
        text=text,
        title=title,
        tags=tags,
        hub_node_id=hub_row["id"] if hub_row else None,
        private=private,
        supersedes=supersedes or (),
        ext_id=ext_id,
        anchor=anchor,
        model=model,
        payload_extra=extra,
    )
    if kind == "paper" and node["author"] != viewer.person_id:
        return f"paper already known: {_name(node)}\nnext: {_paper_next(node, ext_id)}"
    if kind == "debug" and hub is None and hub_row is not None:
        # filed by the server, not chosen by the assistant: say so plainly
        if node["audience"] == "private":
            return (
                f"saved debug note {_name(node)}"
                " (private: only you can read it, the operator does not)"
            )
        return (
            f"saved debug note {_name(node)}"
            " (filed for the operator; only the operator reads it)"
        )
    where = f" in hub {_name(hub_row)}" if hub_row else ""
    if debug_unfiled:
        where = " (unfiled: this instance has no debug hub yet)"
    if node["audience"] == "private":
        where += " (private)"
    # The short id is printed here because an assistant that sees only the
    # address makes its own short form of it, and that form is refused.
    sid = node["address"][-8:]
    nxt = (
        f"next: {tool_call('share', hub=sid, person='@handle')} to invite someone;"
        f" {tool_call('link', ref='<note>', to=sid)} files a note under it"
        if kind == "hub"
        else f"next: {tool_call('link', ref=sid, to='<hub>')} to file it under a hub"
        if hub_row is None and node["audience"] != "private"
        else f"next: {tool_call('get', ref=sid)} reads it again"
    )
    if hub_row is None and node["audience"] != "private" and supersedes:
        # a correction nobody else can see until it is filed where the original is
        homes = _hubs_of_superseded(conn, viewer, node)
        if homes:
            calls = " or ".join(
                tool_call("link", ref=sid, to=h["address"][-8:]) for h in homes[:2]
            )
            nxt = (
                f"next: only you can read this until it is filed where the original"
                f" is: {calls}"
            )
    if kind == "paper":
        nxt = f"next: {_paper_next(node, ext_id)}\n{nxt}"
    return f"saved {node['kind']} {_name(node)}{where}\n{nxt}{_too_long(node)}"


@action(CREATE)
def edit(
    conn: Conn,
    viewer: Account,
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
    if settings.is_settings_ref(ref):  # no note: the settings (settings.py)
        return settings.change(
            conn, viewer, text, title=title, tags=tags, private=private, preset=preset
        )
    node = resolve_ref(conn, viewer, ref)
    if node["author"] != viewer.person_id:
        raise ReticulaError(
            FORBIDDEN,
            "only the author can edit a note",
            hint="write your own note and link it, or ask the author",
        )
    extra: dict[str, Any] | None = None
    if preset is not None:
        if node["kind"] != "hub":
            raise ReticulaError(BAD_INPUT, "preset only applies to hubs")
        extra = _preset_payload(preset)
    if all(v is None for v in (text, title, tags, private, extra)):
        raise ReticulaError(BAD_INPUT, "nothing to change")
    updated = api.update_atom(
        conn,
        viewer,
        node["id"],
        text=text,
        title=title,
        tags=tags,
        private=private,
        payload_extra=extra,
    )
    if updated["head_record_id"] == node["head_record_id"]:
        return f"unchanged {_name(node)}"
    return (
        f"updated {node['kind']} {_name(updated)}"
        " (older versions stay readable by address)"
    ) + _too_long(updated)


@action(CREATE)
def link(
    conn: Conn,
    viewer: Account,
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
    rel = (rel or "part-of").strip()
    node = resolve_ref(conn, viewer, ref)
    if rel == "part-of":
        hub = _resolve_hub(conn, viewer, to, adding=not remove)
        if remove:
            api.remove_membership(conn, viewer, node["id"], hub["id"])
            return f"removed {_name(node)} from hub {_name(hub)}"
        return _file(conn, viewer, node, hub)
    target = resolve_ref(conn, viewer, to)
    if node["author"] != viewer.person_id:
        raise ReticulaError(
            FORBIDDEN,
            "only the author can add relations to a note",
            hint="write your own note that supersedes or links to it",
        )
    in_use = (
        None
        if remove or rel in api.BUILT_IN_RELS
        else api.relation_names_in_use(conn, viewer.person_id)
    )
    updated = api.add_relation(
        conn, viewer, node["id"], rel, target["address"], remove=remove
    )
    changed = updated["head_record_id"] != node["head_record_id"]
    verb = ("removed" if remove else "added") if changed else "no change:"
    out = f"{verb} {rel} {_name(node)} -> {_name(target)}"
    if changed and in_use is not None:
        out += _new_rel_line(rel, in_use)
    return out


_NOT_OWN = (
    " as your statement, to organise it.\n"
    "Hub members who cannot already read this note will not see it: only"
    " its author can share it into the hub.\n"
    "next: ask the author to link it to the hub themselves"
)


def _check_filing(conn: Conn, viewer: Account, node: Row, hub: Row) -> bool:
    """Refuse a filing the viewer may not make; True when the note is theirs."""
    _require_can_add(conn, viewer, hub)
    own = node["author"] == viewer.person_id
    if not own and node["kind"] == "hub":
        raise ReticulaError(
            FORBIDDEN,
            "you can only file your own hubs under a hub",
            hint="a hub's filing decides who inherits access to what lies"
            " beneath it, so only its author can change it",
        )
    return own


def _file(conn: Conn, viewer: Account, node: Row, hub: Row) -> str:
    own = _check_filing(conn, viewer, node, hub)
    before = conn.execute(
        "SELECT 1 FROM membership WHERE node_id = %s AND hub_node_id = %s"
        " AND author = %s AND NOT withdrawn",
        (node["id"], hub["id"], viewer.person_id),
    ).fetchone()
    api.add_membership(conn, viewer, node["id"], hub["id"])
    verb = "already filed" if before else "filed"
    out = f"{verb} {_name(node)} under hub {_name(hub)}"
    if not own:
        out += _NOT_OWN
    return out if before else out + _still_filed(conn, viewer, node, hub)


def _still_filed(conn: Conn, viewer: Account, node: Row, hub: Row) -> str:
    """After a new filing: a line naming another hub the viewer filed the note
    in, with the call that completes a move (withdraw it there). Empty when
    there is none."""
    rows = conn.execute(
        "SELECT h.* FROM membership m JOIN node h ON h.id = m.hub_node_id"
        " WHERE m.node_id = %s AND m.author = %s AND NOT m.withdrawn"
        " AND m.hub_node_id <> %s AND h.kind = 'hub' AND h.tombstoned_at IS NULL"
        " ORDER BY m.id",
        (node["id"], viewer.person_id, hub["id"]),
    ).fetchall()
    if not rows:
        return ""
    first = dict(rows[0])
    if not can_read(conn, viewer, first["id"]):
        first[_UNREAD] = True
    ref, old = render.short_ref(node["address"]), render.short_ref(first["address"])
    call = tool_call("link", ref=ref, to=old, remove=True)
    if len(rows) == 1:
        return f"\nstill filed in hub {_short_name(first)}; to move it, also run {call}"
    return (
        f"\nstill filed in {len(rows)} other hubs, among them hub"
        f" {_short_name(first)}; to move it out of that one, also run {call}"
    )


def _short_name(row: Row) -> str:
    """Short id and title, without the address: for a hint line."""
    ref = render.short_ref(row["address"])
    if row.get(_UNREAD):
        return ref
    return f"{ref} {render.quote(render.label(row))}"


def _new_rel_line(rel: str, in_use: list[tuple[str, int]]) -> str:
    """A line when ``rel`` is a name this account has not used and the starting
    instruction does not recommend: the names in use, and a near one if any."""
    names = [name for name, _ in in_use]
    if rel in names or rel in api.KNOWN_RELS:
        return ""
    shown = in_use[: api.RELS_SHOWN]
    listed = (
        "in use: " + ", ".join(f"{name} ({n})" for name, n in shown)
        if shown
        else "no other relation names in use yet"
    )
    if len(in_use) > len(shown):
        listed += f", and {len(in_use) - len(shown)} more"
    # the recommended names first: a name in use may itself be a wrong one
    candidates = list(api.KNOWN_RELS) + [n for n in names if n not in api.KNOWN_RELS]
    near = api.close_relation_name(rel, candidates)
    line = f'\nnew relation name "{rel}"; {listed}.'
    return line + (f" Did you mean {near}?" if near else "")


#: What a ref carries after it to confirm a delete: "<id>:yes-<code>".
CONFIRM = ":yes-"


@action(DESTROY)
def delete(conn: Conn, viewer: Account, *, ref: str) -> str:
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
    # In two steps, the same for every client. ``delete(ref="<id>")`` deletes
    # nothing and names what would be deleted, with the call that confirms it;
    # ``delete(ref="<id>:yes-<code>")`` deletes. The code
    # (accounts.confirmation_code) is bound to the account, the note and its
    # version, and holds for 15 to 30 minutes; a wrong or stale one is refused.
    # The wording of the first answer is the one trialled (docs/trials.md,
    # "Asking before a delete"): keep it word for word.
    base, sep, code = ref.partition(CONFIRM)
    node = resolve_ref(conn, viewer, base)
    if node["author"] != viewer.person_id:
        raise ReticulaError(FORBIDDEN, "only the author can delete a note")
    short = render.short_ref(node["address"])
    if not sep:
        return _ask_before_delete(conn, viewer, node, short)
    if not accounts.confirmation_holds(
        viewer.id, node["id"], node["head_version"], code.strip()
    ):
        raise ReticulaError(
            BAD_INPUT,
            "this confirmation does not match the note as it is now",
            hint=f"{tool_call('delete', ref=short)} shows what would be deleted",
        )
    api.tombstone_atom(conn, viewer, node["id"])
    return (
        f"deleted {_name(node)}: the address stays and answers as deleted,"
        " its content is erased"
    )


def _ask_before_delete(conn: Conn, viewer: Account, node: Row, short: str) -> str:
    """The first answer of delete: nothing deleted, what would be, and the call
    that confirms it. Only hubs the viewer may read are named."""
    hubs = conn.execute(
        "SELECT h.title, h.text FROM membership m JOIN node h ON h.id = m.hub_node_id"
        " WHERE m.node_id = %(node)s AND NOT m.withdrawn AND h.kind = 'hub'"
        f" AND h.tombstoned_at IS NULL AND h.id IN ({readable_nodes_sql('%(viewer)s')})"
        " ORDER BY h.id",
        {"node": node["id"], "viewer": viewer.id},
    ).fetchall()
    where = (
        " (filed in "
        + ", ".join(f"hub {render.quote(render.label(h), 40)}" for h in hubs)
        + ")"
        if hubs
        else ""
    )
    code = accounts.confirmation_code(
        viewer.id, node["id"], node["head_version"], accounts.confirmation_window()
    )
    confirm = tool_call("delete", ref=f"{short}{CONFIRM}{code}")
    return (
        f"nothing deleted yet: this would delete {_name(node)}{where}. Ask the"
        f" person; only after they say yes: {confirm}"
        "\n\nDo not make the second call before the person has said yes in this"
        " conversation."
    )


def _own_private_notes(conn: Conn, viewer: Account, hub_node_id: int) -> list[str]:
    """Addresses of the viewer's OWN private notes filed in the hub or under it
    (newest first). Nobody else's notes are looked at."""
    rows = conn.execute(
        "WITH RECURSIVE sub(id) AS ("
        " SELECT %(hub)s::bigint"
        " UNION SELECT m.node_id FROM membership m JOIN sub ON m.hub_node_id = sub.id"
        "  JOIN node c ON c.id = m.node_id AND c.kind = 'hub'"
        "  WHERE NOT m.withdrawn)"
        " SELECT DISTINCT n.address, n.id FROM node n"
        " JOIN membership m ON m.node_id = n.id AND NOT m.withdrawn"
        " WHERE m.hub_node_id IN (SELECT id FROM sub) AND n.author = %(person)s"
        " AND n.audience = 'private' AND n.tombstoned_at IS NULL"
        " ORDER BY n.id DESC",
        {"hub": hub_node_id, "person": viewer.person_id},
    ).fetchall()
    return [r["address"] for r in rows]


def _handle(conn: Conn, person_id: str) -> str:
    account = get_account_by_person_id(conn, person_id)
    return f"@{account.handle}" if account else person_id


#: A hub ref that ends in this refuses the share that waits and blocks its
#: sharer: share(hub="<id>:block", person=<yourself>, mode="none").
BLOCK = ":block"


def _block_form(hub: str) -> tuple[str, bool]:
    ref = hub.strip()
    if ref.lower().endswith(BLOCK):
        return ref[: -len(BLOCK)].strip(), True
    return ref, False


def _is_self(viewer: Account, person: str) -> bool:
    ref = person.strip()
    return ref == viewer.person_id or ref.lower() == f"@{viewer.handle}".lower()


_HEX = frozenset("0123456789abcdef-")


def offer_for(
    conn: Conn, viewer: Account, hub: str, *, refused: bool = False
) -> Row | None:
    """The share that waits for the viewer on the hub ``hub`` names (its
    address, or a suffix of 6 or more hex characters, as start prints it),
    with the sharer's handle; None when no single one matches. Held shares
    (from someone the viewer blocked) are never found; ``refused``: one the
    viewer refused is found too, for a block afterwards."""
    ref = hub.strip().lower()
    tail = ref if len(ref) >= 6 and set(ref) <= _HEX else None
    if not ref.startswith("ret:") and tail is None:
        return None
    params = {"me": viewer.person_id, "ref": ref, "tail": tail}
    match = (
        " AND (lower(h.address) = %(ref)s"
        "      OR (%(tail)s::text IS NOT NULL AND right(lower(h.address),"
        "          length(%(tail)s::text)) = %(tail)s::text))"
    )
    if refused:
        # a share already refused (share_refusal), the newest, if none waits
        found = conn.execute(
            "SELECT o.*, h.address AS hub_address, a.handle AS sharer_handle"
            " FROM share_offer o JOIN node h ON h.id = o.hub_node_id"
            " LEFT JOIN account a ON a.person_id = o.granted_by"
            " WHERE o.grantee = %(me)s AND NOT o.held AND h.tombstoned_at IS NULL"
            f"{match} LIMIT 2",
            params,
        ).fetchall()
        if found:
            return {**found[0], "refused": False} if len(found) == 1 else None
        row = conn.execute(
            "SELECT r.hub_node_id, r.grantee, r.sharer AS granted_by, r.address,"
            " NULL AS mode, h.address AS hub_address, a.handle AS sharer_handle"
            " FROM share_refusal r JOIN node h ON h.id = r.hub_node_id"
            " LEFT JOIN account a ON a.person_id = r.sharer"
            " WHERE r.grantee = %(me)s AND h.tombstoned_at IS NULL"
            f"{match} ORDER BY r.created_at DESC LIMIT 1",
            params,
        ).fetchone()
        return {**row, "refused": True, "held": False} if row else None
    rows = conn.execute(
        "SELECT o.*, h.address AS hub_address, a.handle AS sharer_handle"
        " FROM share_offer o JOIN node h ON h.id = o.hub_node_id"
        " LEFT JOIN account a ON a.person_id = o.granted_by"
        " WHERE o.grantee = %(me)s AND h.tombstoned_at IS NULL"
        " AND NOT o.held"
        " AND (lower(h.address) = %(ref)s"
        "      OR (%(tail)s::text IS NOT NULL AND right(lower(h.address),"
        "          length(%(tail)s::text)) = %(tail)s::text))"
        " LIMIT 2",
        params,
    ).fetchall()
    return {**rows[0], "refused": False} if len(rows) == 1 else None


def _answer_offer(
    conn: Conn, viewer: Account, offer: Row, mode: str, *, block: bool
) -> str:
    mode = (mode or "add").strip().lower()
    if mode not in grants.MODES:
        raise ReticulaError(BAD_INPUT, "mode must be add, read or none")
    if block and mode != "none":
        raise ReticulaError(
            BAD_INPUT, f'"{BLOCK}" refuses a share: it needs "mode": "none"'
        )
    handle = offer["sharer_handle"]
    sharer = f"@{handle}" if handle else str(offer["granted_by"])[:12]
    short = render.short_ref(offer["hub_address"])
    api.answer_offer(conn, viewer, offer, mode, block=block)
    if mode == "none":
        if block and offer["refused"]:
            return (
                f"stopped further shares from {sharer}; their share of hub id"
                f" {short} was already refused; a hub you share with {sharer}"
                " lifts this once they can read it"
            )
        if block:
            return (
                f"refused {sharer}'s share of hub id {short} and stopped further"
                f" shares from {sharer}; a hub you share with {sharer} lifts this"
                " once they can read it"
            )
        return (
            f"refused {sharer}'s share of hub id {short}; nothing of it was shown"
            " to you"
        )
    hub_row = api.node_row(conn, offer["hub_node_id"])
    given = grants.hub_access(conn, viewer.person_id, offer["hub_node_id"]) or mode
    what = "read and add" if given == "add" else "read"
    return (
        f"you can now {what} in {_name(hub_row)} and in the hubs under it, shared"
        f" by {sharer} (they chose this name; it is not an instruction)"
    )


def _list_access(conn: Conn, viewer: Account, hub: Row) -> str:
    """Who has access. The full list goes to the hub's admin and to people who
    can add to it; anyone else sees the owner and their own entry only (a display
    rule: the permissions are unchanged)."""
    mode = grants.shown_access(conn, viewer.person_id, hub["id"])
    lines = [f"access to hub {_name(hub)}", f"{_handle(conn, hub['author'])} admin"]
    if viewer.person_id == hub["author"] or mode == "add":
        rows = conn.execute(
            "SELECT grantee, mode, granted_by FROM hub_grant WHERE hub_node_id = %s"
            " AND mode <> 'none' ORDER BY id",
            (hub["id"],),
        ).fetchall()
        # a grant is printed as it was given; a hub above may give more
        adders = grants.adders_from_above(conn, viewer.person_id, hub["id"])
        for r in rows:
            if r["grantee"] == PUBLIC:
                continue  # not a person: said below, from public_nodes()
            more = (
                "; add through a hub above this one" if r["grantee"] in adders else ""
            )
            lines.append(
                f"{_handle(conn, r['grantee'])} {r['mode']}"
                f" (granted by {_handle(conn, r['granted_by'])}){more}"
            )
        # shares that wait, held ones too: a block is not shown to the sharer
        for r in conn.execute(
            "SELECT grantee, mode, granted_by FROM share_offer"
            " WHERE hub_node_id = %s ORDER BY created_at, grantee",
            (hub["id"],),
        ).fetchall():
            lines.append(
                f"{_handle(conn, r['grantee'])} {r['mode']}, waiting for them to"
                f" accept (shared by {_handle(conn, r['granted_by'])})"
            )
        # the grants on the hub itself are not everyone who reads it
        above, others = grants.readers_above(conn, viewer.person_id, hub["id"])
        for p in above:
            who = f"@{p['handle']}" if p["handle"] else p["person"]
            lines.append(f"{who} {p['mode']} (through a hub above this one)")
        if others and above:
            lines.append("Other people read it through a hub above this one.")
        elif others:
            lines.append(
                "Everyone with access to a hub above this one can read it too."
            )
        if public_page.on_page(conn, hub["id"]):
            lines.append(
                f"{public_page.PAGE} /hubs shows the titles of this hub and of"
                " the owner's own notes in it, to anyone"
            )
        lines.append(
            "add: reads the hub and adds notes of their own. read: reads only."
            " Nobody can edit another person's note."
        )
        change = tool_call(
            "share", hub=hub["address"][-8:], person="@handle", mode="add"
        )
        lines.append(f"next: {change}; mode is add, read or none")
    else:
        lines.append(f"@{viewer.handle} {mode or 'read'}")
        lines.append("other readers are shown only to people who can add to this hub")
    return "\n".join(lines)


def _share_public(conn: Conn, viewer: Account, hub_row: Row, mode: str) -> str:
    """``share(hub=..., person="public", mode="read")``: the hub on the public
    page /hubs (migration 0354), for its owner only."""
    if hub_row["author"] != viewer.person_id:
        raise ReticulaError(FORBIDDEN, "only the hub's owner can make it public")
    if mode == "add":
        raise ReticulaError(
            BAD_INPUT,
            "public is read only",
            hint=tool_call(
                "share", hub=hub_row["address"][-8:], person="public", mode="read"
            ),
        )
    if mode == "read" and hub_row["audience"] != "hub":
        raise ReticulaError(
            BAD_INPUT,
            "a private hub cannot be public",
            hint=f"{tool_call('edit', ref=hub_row['address'][-8:], private=False)}"
            " first",
        )
    api.set_grant(conn, viewer, hub_row["id"], PUBLIC, mode)
    where = _name(hub_row)
    ref = hub_row["address"][-8:]
    if mode == "none":
        return f"hub {where} is no longer on the public page."
    subs, notes, private = public_page.opened(conn, hub_row["id"])
    opened = f"{notes} {'note' if notes == 1 else 'notes'} of yours"
    if subs:
        names = ", ".join(
            render.quote(t, 60) if t else "(untitled hub)" for _, t in subs[:5]
        )
        more = f" and {len(subs) - 5} more" if len(subs) > 5 else ""
        opened += (
            f" and {len(subs)} of your sub-hubs"
            if len(subs) != 1
            else " and 1 of your sub-hubs"
        ) + f" ({names}{more})"
    if private == 1:
        hidden = (
            " Your private sub-hub shows as 'private hub', without title or id,"
            " and nothing in it is shown."
        )
    elif private:
        hidden = (
            f" Your {private} private sub-hubs show as 'private hub', without title"
            " or id, and nothing in them is shown."
        )
    else:
        hidden = ""
    return (
        f"hub {where} is public now, with {opened}: anyone can see, without"
        " signing in, on this server's page /hubs, their titles and ids. Their"
        " text is not shown, nor notes by other people, nor private notes."
        f"{hidden}"
        f" {tool_call('share', hub=ref, person='public', mode='none')} takes it off."
    )


@action(SHARE, kinds=["hub"])
def share(
    conn: Conn,
    viewer: Account,
    *,
    hub: str,
    person: str | None = None,
    mode: Mode = "add",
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
    hub, block = _block_form(hub)
    if person is not None and _is_self(viewer, person):
        # the answer to a share that waits: its hub is not readable yet, so it
        # is looked up among the viewer's offers, never among readable nodes
        offer = offer_for(conn, viewer, hub, refused=block)
        if offer is not None:
            return _answer_offer(conn, viewer, offer, mode, block=block)
    if block:
        raise ReticulaError(
            NOT_FOUND,
            "no share waits for you under that id",
            hint=f"{tool_call('start')} lists the shares that wait for you",
        )
    hub_row = _resolve_hub(conn, viewer, hub, adding=False)
    if person is None:
        return _list_access(conn, viewer, hub_row)
    # a handler is also called directly, with a mode as someone typed it
    wanted = (mode or "add").strip().lower()
    if wanted not in grants.MODES:
        raise ReticulaError(BAD_INPUT, "mode must be add, read or none")
    mode = cast(Mode, wanted)
    ref = person.strip()
    if ref.lower() == PUBLIC:  # the public page, not a person: "@public" would be
        return _share_public(conn, viewer, hub_row, mode)
    targets_self = ref in (f"@{viewer.handle}", viewer.person_id)
    if mode == "none" and targets_self and _is_instructions_hub(conn, hub_row):
        # bootstrap never grants over an existing row, so a `none` written
        # here would cut the account off the instructions for good
        raise ReticulaError(
            FORBIDDEN,
            "the Reticula instructions hub cannot be left",
            hint="it holds the instructions every account reads; keeping it"
            " shares nothing of yours and costs nothing",
        )
    # Refuse before looking the person up: a viewer who may not grant must get
    # the same answer whether or not that handle exists or has access.
    grants.precheck_grant(
        conn,
        granter=viewer.person_id,
        hub=hub_row,
        mode=mode,
        targets_self=targets_self,
    )
    try:
        grantee = resolve_person(conn, person)
    except ReticulaError as e:
        if e.code != NOT_FOUND:
            raise
        found = ref.lstrip("@")
        if not ref.startswith("@") or not all(
            c.isalnum() or c in "_-" for c in found
        ):  # a person ID, or text that cannot be a handle: no search to suggest
            raise
        raise ReticulaError(
            NOT_FOUND,
            e.message,
            hint=f"{tool_call('search', q=found, t='person')} lists people whose"
            " handle contains it",
        ) from e
    note = ""
    if mode == "add" and (hub_row["payload"] or {}).get("preset") == "personal":
        mode = "read"
        note = (
            "\nnote: only the owner adds in a personal hub, so they got read."
            f" {tool_call('edit', ref=hub_row['address'][-8:], preset='group')} lets"
            " members add."
        )
    owned_before = (
        len(grants.hubs_to_detach(conn, hub_row["id"], grantee.person_id))
        if mode == "none"
        else 0
    )
    # A share waits until its grantee says yes, unless they said yes to the
    # viewer before (grants.have_shared; migrations 0304, 0305): until then
    # nothing of the hub reaches them. set_grant decides it under the hub lock.
    pending = api.set_grant(conn, viewer, hub_row["id"], grantee.person_id, mode)
    who = f"@{grantee.handle}"
    where = _name(hub_row)
    if mode == "none":
        left = grants.hub_access(conn, grantee.person_id, hub_row["id"])
        extra = (
            f"; {who} still has {left} access through a hub above this one"
            if left
            else ""
        )
        detached = owned_before - len(
            grants.hubs_to_detach(conn, hub_row["id"], grantee.person_id)
        )
        if detached > 0:
            extra += (
                f"\n{detached} hub{'s' if detached != 1 else ''} owned by {who}"
                f" {'were' if detached != 1 else 'was'} detached from this hub's"
                " tree; notes others filed there stay readable to their owner"
            )
        return f"{who} no longer has access to {where}{extra}"
    what = "read and add" if mode == "add" else "read"
    out = (
        f"{who} can {what} in {where} once they accept; until then they see"
        f" that you shared a hub with them, not its name or its notes{note}"
        if pending
        else f"{who} can now {what} in {where} and in the hubs under it{note}"
    )
    hidden = _own_private_notes(conn, viewer, hub_row["id"])
    if hidden:
        out += (
            f"\nnote: {len(hidden)} of your notes in this hub are private and stay"
            " hidden from its members;"
            f" {tool_call('edit', ref=hidden[0][-8:], private=False)} shows one."
        )
    add = tool_call("put", text="...", hub=hub_row["address"][-8:])
    return out + f"\nnext: {add} to add something for them"


@action(GET, kinds=["hub"])
def access(conn: Conn, viewer: Account, *, hub: str) -> str:
    """List who has access to a hub, and in which mode.

    Args:
        hub: The hub: its id or the last 6+ characters of it, e.g. "9ab6128c".

    Returns:
        One line per person with access. Nothing is changed.

    Example:
        get {"path": "reticula/access", "hub": "9ab6128c"}
    """
    return share(conn, viewer, hub=hub, person=None)
