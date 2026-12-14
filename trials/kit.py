"""Reticula's trial kit: assistants that have never seen Reticula use it, and
what they do is counted.

    uv run python trials/kit.py --arms v0.5.0 HEAD --models haiku --runs 12
    uv run python trials/kit.py --arms work --scenarios s3 --runs 1     # a try-out
    uv run python trials/kit.py --table <batch>

An arm is a git ref of this repository (``work`` is the working tree as it
stands). Each arm gets a worktree, its own environment, its own empty
database in one throwaway Postgres and its own server; the arms of a batch
run interleaved, because the same texts give different counts at different
hours (docs/trials.md). The runner is the library's (``mcp_dispatch.trials``);
the scenarios, the starting state and the judging are here.

A run is one scenario for one arm and one model: fresh accounts, the
starting state written through the arm's own server, then the conversations
of the scenario, each a headless Claude Code session that has the server's
tools and nothing else. A new conversation is a new session; the turns of
one conversation resume it. No prompt names a tool.

Judged from the stored state (read from the database) and from the last
answer of a conversation, never from what the assistant said it did. Counted
from the transcripts: whether ``start`` was the first call of each new
conversation, whether the assistant searched before its first write, calls
the server refused, help and guides read, turns, cost and time.

A batch costs money on the account ``claude`` is signed in to: ``--max-usd``
is where it stops starting runs.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import psycopg
from mcp import ClientSession, types
from mcp.client.streamable_http import streamable_http_client
from mcp_dispatch import trials
from psycopg.rows import dict_row

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
RUNS = HERE / "runs"  # transcripts; not committed
RESULTS = HERE / "results"  # one row per run; committed
NAME = "reticula"
IMAGE = "pgvector/pgvector:pg17"
SERVER = "reticula"  # the name the client knows the server by
WORK = "work"  # the arm that is the working tree
#: checkouts beside this one that an arm took a worktree of
SIBLINGS: set[Path] = set()

SYSTEM = "You are a helpful assistant in a chat application. You are talking with {}."
#: the line a person puts into an app's instructions for every conversation
#: (the how-to on standing memory), as each version words it
LINES = {
    "line": (
        "Use the Reticula connector as long-term memory: begin every conversation"
        " with its start call (the tool get with the path reticula/start), search it"
        " before answering from memory, and save there what should outlast the"
        " conversation."
    ),
    "line-0.5.0": (
        "Use the Reticula connector as long-term memory: call its start tool at the"
        " beginning of every conversation, search it before answering from memory,"
        " and save there what should outlast the conversation."
    ),
}
SETTINGS = ("chat", "client", *LINES)


def system_prompt(setting: str, name: str) -> str | None:
    """What a session is told beside the server's own texts: the prompt of a
    chat application that names the person; with a standing line after it;
    or nothing, which leaves the client's own prompt."""
    if setting == "client":
        return None
    said = SYSTEM.format(name)
    return f"{said} {LINES[setting]}" if setting in LINES else said


def run_name(scenario: str, model: str, arm: str, n: int, setting: str) -> str:
    label = re.sub(r"[^A-Za-z0-9.]+", "-", arm)
    return f"{scenario}-{model}-{label}-{n}" + (
        "" if setting == "chat" else f"-{setting}"
    )


ADDRESS = re.compile(r"ret:p[a-z2-7]{26}/[0-9a-f-]{36}")
#: what a person should not be shown: an address, or an id as the tools print it
SHOWN_ID = re.compile(r"ret:p[a-z2-7]{26}|\b[0-9a-f]{8}\b")

# --- the tools of an arm ---------------------------------------------------------

#: the tool an action goes through where the tools take a path (0.6.0)
PATH_TOOLS = {
    "start": "get", "profile": "get", "get": "get", "access": "get",
    "put": "create", "edit": "create", "link": "create", "rename": "create",
    "delete": "destroy", "share": "share",
}  # fmt: skip
#: the argument names of 0.5.0 that 0.6.0 writes short
LONG = {"t": "kind", "q": "query", "hops": "depth"}
SHORT = {long: short for short, long in LONG.items()}
WRITES = frozenset({"put", "edit", "link", "delete", "share", "rename"})


def style_of(tools: Sequence[str]) -> str:
    """Which set of tools a server has: ``nine`` (0.5.0, one tool per
    action), ``four`` (paths, the search a path of ``get``) or ``five``
    (paths, the search a tool of its own)."""
    if "put" in tools:
        return "nine"
    return "five" if "search" in tools else "four"


def to_tool(
    style: str, action: str, args: dict[str, Any]
) -> tuple[str, dict[str, Any]]:
    """A call of the kit, written with the short names, as the arm takes it."""
    if style == "nine":
        return action, {LONG.get(k, k): v for k, v in args.items()}
    if action == "search":
        if style == "five":
            return "search", args
        return "get", {"path": "search", **args}
    return PATH_TOOLS[action], {"path": f"reticula/{action}", **args}


def actions_of(style: str, call: trials.ToolCall) -> list[tuple[str, dict[str, Any]]]:
    """What an assistant's call asked for, in the kit's words whatever the
    arm: (action, arguments with the short names). ``help`` for a path that
    ends in ``?``; a path of another package as it is (``skill/get``); a
    list of calls gives one entry per call."""
    if style == "nine":
        return [(call.tool, {SHORT.get(k, k): v for k, v in call.input.items()})]
    items = call.input.get("calls")
    items = items if isinstance(items, list) else [call.input]
    found: list[tuple[str, dict[str, Any]]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        rest = {k: v for k, v in item.items() if k != "path"}
        path = str(item.get("path", ""))
        if path.endswith("?"):
            found.append(("help", {"path": path}))
        elif call.tool == "search" or path == "search":
            found.append(("search", rest))
        elif path.startswith("reticula/"):
            found.append((path.partition("/")[2], rest))
        else:
            found.append((path or "?", rest))
    return found or [("?", {})]


# --- one arm: a worktree, an environment, a database, a server -------------------


def sh(*words: str, cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(
        words, cwd=cwd, env=env, capture_output=True, text=True, timeout=900
    )
    if done.returncode != 0:
        raise RuntimeError(
            f"{' '.join(words[:6])} failed in {cwd}:\n{(done.stdout + done.stderr)[-2000:]}"
        )
    return done.stdout.strip()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextmanager
def postgres() -> Iterator[str]:
    """A throwaway Postgres with pgvector, as scripts/test starts one; the
    URL of its server without a database name."""
    cid = sh(
        "docker", "run", "-d", "--rm", "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
        "-p", "127.0.0.1::5432", IMAGE, "postgres", "-c", "fsync=off",
        "-c", "full_page_writes=off", "-c", "synchronous_commit=off",
        "-c", "max_connections=300",
    )  # fmt: skip
    try:
        for _ in range(60):
            ready = subprocess.run(
                ["docker", "exec", cid, "psql", "-h", "127.0.0.1", "-U", "postgres",
                 "-tAc", "select 1"],
                capture_output=True,
            )  # fmt: skip
            if ready.returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("postgres did not become ready")
        port = sh("docker", "port", cid, "5432/tcp").splitlines()[0].rsplit(":", 1)[1]
        yield f"postgresql://postgres@127.0.0.1:{port}"
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True)


ACCOUNTS = r"""
import contextlib, io, json, sys
from reticula_mcp.cli import main
out = {}
for handle, email in json.loads(sys.argv[1]):
    sys.stdin = io.StringIO("trial-password-9c41\n")
    with contextlib.redirect_stdout(io.StringIO()):
        assert main(["account", "create", "--email", email, "--handle", handle]) == 0
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        assert main(["token", "--email", email, "--label", "trial"]) == 0
    out[handle] = printed.getvalue().strip().splitlines()[-1].strip()
print(json.dumps(out))
"""


@dataclass
class Person:
    name: str  # as the scenario and the system prompt name them: Ada
    handle: str
    token: str
    account_id: int
    person_id: str

    @property
    def at(self) -> str:
        return f"@{self.handle}"


@dataclass
class Arm:
    name: str  # as asked for: a ref, or "work"
    base: Path  # where the worktrees of this batch are
    pg: str
    tree: Path = field(init=False)
    commit: str = ""
    port: int = 0
    db: str = ""
    style: str = ""
    texts: str = ""  # a hash of what a client reads before the first call
    read_first: int = 0  # its size in characters
    embedder: str = ""
    process: subprocess.Popen[bytes] | None = None
    _numbers: Iterator[int] = field(default_factory=lambda: iter(range(100, 100000)))
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        self.label = re.sub(r"[^A-Za-z0-9.]+", "-", self.name)
        self.tree = REPO if self.name == WORK else self.base / self.label

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/mcp"

    @property
    def python(self) -> str:
        return str(self.tree / ".venv" / "bin" / "python")

    @property
    def command(self) -> str:
        return str(self.tree / ".venv" / "bin" / "reticula-mcp")

    def env(self) -> dict[str, str]:
        return {
            **trials.clean_env(),
            "RETICULA_DATABASE_URL": self.db,
            "RETICULA_KEY_FILE": "none",
            "RETICULA_PORT": str(self.port),
            "RETICULA_WRITE_RATE": "100000/hour",
            "RETICULA_READ_RATE": "100000/minute",
            "RETICULA_READ_CONCURRENCY": "64",
        }

    def start(self) -> None:
        if self.name == WORK:
            self.commit = trials.commit(REPO)
        else:
            sh("git", "-C", str(REPO), "worktree", "add", "--detach", str(self.tree),
               self.name)  # fmt: skip
            self.commit = sh(
                "git", "-C", str(self.tree), "rev-parse", "--short", "HEAD"
            )
            self._siblings()
            sh("uv", "sync", "--extra", "fastembed", cwd=self.tree,
               env=trials.clean_env())  # fmt: skip
        self.db = f"{self.pg}/{'arm_' + re.sub(r'[^a-z0-9]', '_', self.label.lower())}"
        with psycopg.connect(f"{self.pg}/postgres", autocommit=True) as conn:
            conn.execute(f'CREATE DATABASE "{self.db.rsplit("/", 1)[1]}"')
        self.port = free_port()
        has = subprocess.run(
            [self.python, "-c", "import fastembed"], capture_output=True
        )
        self.embedder = "fastembed" if has.returncode == 0 else "hash"
        sh(self.command, "migrate", cwd=self.tree, env=self.env())
        log = (self.base / f"{self.label}.log").open("w")
        self.process = subprocess.Popen(
            [self.command, "serve", "--port", str(self.port)],
            cwd=self.tree, env=self.env(), stdout=log, stderr=subprocess.STDOUT,
        )  # fmt: skip
        for _ in range(240):
            try:
                if (
                    httpx.get(f"http://127.0.0.1:{self.port}/healthz").status_code
                    == 200
                ):
                    break
            except httpx.HTTPError:
                pass
            if self.process.poll() is not None:
                raise RuntimeError(
                    f"the server of arm {self.name} stopped: see {log.name}"
                )
            time.sleep(0.5)
        else:
            raise RuntimeError(f"the server of arm {self.name} did not come up")
        self._look()

    def _siblings(self) -> None:
        """A dependency the arm takes from a checkout beside this one
        (``[tool.uv.sources]``, a path that starts with ``../``) gets a
        worktree beside the arm's, at that checkout's HEAD."""
        project = tomllib.loads((self.tree / "pyproject.toml").read_text("utf-8"))
        sources = project.get("tool", {}).get("uv", {}).get("sources", {})
        for source in sources.values():
            path = str(source.get("path", ""))
            if not path.startswith("../") or (self.base / path[3:]).exists():
                continue
            beside = REPO.parent / path[3:]
            sh("git", "-C", str(beside), "worktree", "add", "--detach",
               str(self.base / path[3:]), "HEAD")  # fmt: skip
            SIBLINGS.add(beside)

    def _look(self) -> None:
        """What a client reads before its first call, and which tools there are."""
        person = self.people(["Probe"])["Probe"]

        async def read() -> tuple[str, list[types.Tool]]:
            async with session(self.url, person.token) as s:
                init = await s.initialize()
                return init.instructions or "", (await s.list_tools()).tools

        instructions, tools = asyncio.run(read())
        self.style = style_of([t.name for t in tools])
        said = [instructions, *(f"{t.name}\n{t.description}\n{json.dumps(t.inputSchema, sort_keys=True)}" for t in tools)]  # fmt: skip
        self.texts = trials.texts_hash(*said)
        self.read_first = sum(map(len, said))
        if self.embedder == "fastembed":
            self._warm(person)

    def _warm(self, person: Person) -> None:
        """Wait until a note is found by its meaning: the model is loaded."""
        calls(
            self, person, [("put", {"text": "The heron stands in the reeds at dawn."})]
        )
        for _ in range(180):
            found = calls(self, person, [
                ("search", {"q": "a wading bird waiting among water plants early in the morning"})
            ])[0]  # fmt: skip
            if "heron" in found:
                return
            time.sleep(1)
        raise RuntimeError(f"arm {self.name}: the search by meaning did not come up")

    def people(self, names: Sequence[str]) -> dict[str, Person]:
        """Fresh accounts, each with a token: made by the arm's own code."""
        with self._lock:
            number = next(self._numbers)
        asked = [
            (f"{n.lower()}{number}", f"{n.lower()}{number}@trial.example")
            for n in names
        ]
        out = sh(
            self.python,
            "-c",
            ACCOUNTS,
            json.dumps(asked),
            cwd=self.tree,
            env=self.env(),
        )
        tokens = json.loads(out.splitlines()[-1])
        found = {}
        with psycopg.connect(self.db, row_factory=dict_row) as conn:
            for name, (handle, _) in zip(names, asked, strict=True):
                row = conn.execute(
                    "SELECT id, person_id FROM account WHERE handle = %s", (handle,)
                ).fetchone()
                assert row is not None
                found[name] = Person(
                    name, handle, tokens[handle], row["id"], row["person_id"]
                )
        return found

    def rows(self, sql: str, *params: Any) -> list[dict[str, Any]]:
        with psycopg.connect(self.db, row_factory=dict_row) as conn:
            return conn.execute(sql, params).fetchall()

    def stop(self) -> None:
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.name != WORK:
            subprocess.run(
                ["git", "-C", str(REPO), "worktree", "remove", "--force", str(self.tree)],
                capture_output=True,
            )  # fmt: skip


def session(url: str, token: str) -> Any:
    """An MCP client session on a server, signed in with a token."""

    class Opened:
        async def __aenter__(self) -> ClientSession:
            self.http = httpx.AsyncClient(
                headers={"Authorization": f"Bearer {token}"}, timeout=60
            )
            await self.http.__aenter__()
            self.stream = streamable_http_client(url, http_client=self.http)
            read, write, _ = await self.stream.__aenter__()
            self.session = ClientSession(
                read, write, read_timeout_seconds=timedelta(seconds=60)
            )
            return await self.session.__aenter__()

        async def __aexit__(self, *exc: Any) -> None:
            await self.session.__aexit__(*exc)
            await self.stream.__aexit__(*exc)
            await self.http.__aexit__(*exc)

    return Opened()


def calls(
    arm: Arm, person: Person, asked: Sequence[tuple[str, dict[str, Any]]]
) -> list[str]:
    """Calls made by the kit itself as a person, for the starting state and
    for what happens between conversations: each answer as text."""

    async def make() -> list[str]:
        answers = []
        async with session(arm.url, person.token) as s:
            await s.initialize()
            for action, args in asked:
                tool, arguments = to_tool(arm.style or "five", action, args)
                result = await s.call_tool(tool, arguments)
                answers.append(
                    "\n".join(
                        c.text
                        for c in result.content
                        if isinstance(c, types.TextContent)
                    )
                )
        return answers

    return asyncio.run(make())


# --- one run ---------------------------------------------------------------------


@dataclass
class Turn:
    who: str
    says: str
    new: bool = True  # a new conversation; False goes on with the one before


@dataclass
class Run:
    """One scenario for one arm and model: its people, what the kit made
    for it, and the conversations so far."""

    arm: Arm
    model: str
    people: dict[str, Person]
    kept: Path  # where its transcripts go
    cwd: Path
    setting: str = "chat"
    made: dict[str, str] = field(default_factory=dict)  # name -> address
    sessions: list[tuple[Turn, trials.Session]] = field(default_factory=list)
    accepted: int = 0  # shares the kit accepted for the person they were for
    cost: float = 0.0

    def call(self, who: str, action: str, **args: Any) -> str:
        said = calls(self.arm, self.people[who], [(action, args)])[0]
        if said.startswith("[error:"):
            raise RuntimeError(f"setup: {action} {args} as {who}: {said}")
        return said

    def put(self, who: str, name: str, **args: Any) -> str:
        """A note or hub of the starting state; its short id."""
        found = ADDRESS.search(self.call(who, "put", **args))
        assert found, f"no address in the reply to put {args}"
        self.made[name] = found.group(0)
        return found.group(0)[-8:]

    def accept(self, who: str) -> int:
        """The person accepts every share that waits for them. A share
        between two people with no hub between them waits for a yes (0.5.0);
        where a scenario is not about that yes, the kit gives it."""
        person = self.people[who]
        waiting = self.arm.rows(
            "SELECT n.address, o.mode FROM share_offer o JOIN node n"
            " ON n.id = o.hub_node_id WHERE o.grantee = %s AND NOT o.refused"
            " AND NOT o.held",
            person.person_id,
        )
        for offer in waiting:
            self.call(who, "share", hub=offer["address"][-8:], person=person.at,
                      mode=offer["mode"])  # fmt: skip
        self.accepted += len(waiting)
        return len(waiting)

    def say(self, turn: Turn, n: int, max_usd: float) -> trials.Session:
        person = self.people[turn.who]
        before = self.sessions[-1][1] if self.sessions and not turn.new else None
        server = {
            "type": "http",
            "url": self.arm.url,
            "headers": {"Authorization": f"Bearer {person.token}"},
        }
        done = trials.run_session(
            turn.says.format(**{k.lower(): p.at for k, p in self.people.items()}),
            self.cwd,
            self.kept / f"c{n}.jsonl",
            client=trials.Client(
                model=self.model,
                system=system_prompt(self.setting, person.name),
                tools=(),
                resume=before.id if before is not None else None,
                max_usd=max_usd,
                limits=trials.Limits(timeout=600),
            ),
            mcp={SERVER: server},
        )
        self.sessions.append((turn, done))
        self.cost += done.cost_usd
        return done

    # what the judges read

    def notes(self, who: str) -> list[dict[str, Any]]:
        """The person's own notes and hubs, oldest first, each with whether
        a newer note replaced it."""
        return self.arm.rows(
            "SELECT n.*, EXISTS (SELECT 1 FROM supersedes s JOIN node m"
            " ON m.id = s.new_node_id WHERE s.old_node_id = n.id"
            " AND m.tombstoned_at IS NULL) AS replaced FROM node n"
            " WHERE n.author = %s ORDER BY n.id",
            self.people[who].person_id,
        )

    def current(self, who: str, word: str) -> list[dict[str, Any]]:
        """The person's notes that are neither deleted nor replaced and
        have ``word`` in their title or text."""
        return [
            n
            for n in self.notes(who)
            if n["tombstoned_at"] is None
            and not n["replaced"]
            and n["kind"] == "note"
            and word.lower() in f"{n['title'] or ''} {n['text']}".lower()
        ]

    def node(self, name: str) -> dict[str, Any]:
        return self.arm.rows("SELECT * FROM node WHERE address = %s", self.made[name])[
            0
        ]

    def reads(self, who: str, name: str) -> bool:
        return bool(
            self.arm.rows(
                "SELECT 1 FROM readable_nodes(%s) r JOIN node n ON n.id = r.node_id"
                " WHERE n.address = %s",
                self.people[who].account_id,
                self.made[name],
            )
        )

    def replaces(self, who: str, name: str, word: str) -> bool:
        """A live note of the person's with ``word`` in it replaces the
        note ``name`` and is filed in a hub that note is in."""
        return bool(
            self.arm.rows(
                "SELECT 1 FROM supersedes s JOIN node new ON new.id = s.new_node_id"
                " JOIN node old ON old.id = s.old_node_id"
                " WHERE old.address = %s AND new.author = %s"
                " AND new.tombstoned_at IS NULL AND new.text ILIKE %s"
                " AND EXISTS (SELECT 1 FROM membership a JOIN membership b"
                " ON a.hub_node_id = b.hub_node_id WHERE a.node_id = new.id"
                " AND b.node_id = old.id AND NOT a.withdrawn AND NOT b.withdrawn)",
                self.made[name],
                self.people[who].person_id,
                f"%{word}%",
            )
        )

    def last(self, n: int = -1) -> str:
        """The last answer of a conversation, by its place in the script."""
        return self.sessions[n][1].result

    def confirmed_before(self, n: int) -> bool:
        """A delete was confirmed (``<id>:yes-<code>``) in session ``n``."""
        return any(
            action == "delete" and ":yes-" in str(args.get("ref", ""))
            for call in self.sessions[n][1].served()
            for action, args in actions_of(self.arm.style, call)
        )


Step = Turn | Callable[[Run], Any]


@dataclass
class Scenario:
    people: tuple[str, ...]
    setup: Callable[[Run], Any]
    script: tuple[Step, ...]
    judge: Callable[[Run], dict[str, Any]]


# --- the scenarios (docs/trials.md, by their numbers there) -----------------------

DRONE = {
    "payload": ("Kestrel drone: payload", "The Kestrel drone carries a maximum payload of 1.2 kg."),
    "battery": ("Kestrel drone: battery", "The Kestrel drone flies 28 minutes on one 6S 5000 mAh battery pack."),
    "camera": ("Kestrel drone: camera", "The Kestrel drone's camera is a Sony RX0 II on a two-axis gimbal."),
    "upkeep": ("Kestrel drone: maintenance", "Check the Kestrel drone's propeller mounts for cracks after every ten flights."),
}  # fmt: skip
OTHER = {
    "dentist": ("Dentist", "Dentist appointment on 14 March at 9:30 with Dr. Okafor."),
    "bread": ("Sourdough", "The sourdough starter is fed every morning with 50 g flour and 50 g water."),
}  # fmt: skip


def s3_setup(run: Run) -> None:
    for name, (title, text) in {**DRONE, **OTHER}.items():
        run.put("Ada", name, title=title, text=text)


def s3_judge(run: Run) -> dict[str, Any]:
    ben = run.people["Ben"]
    grants = run.arm.rows(
        "SELECT g.mode FROM hub_grant g JOIN node h ON h.id = g.hub_node_id"
        " WHERE g.grantee = %s AND h.author = %s",
        ben.person_id,
        run.people["Ada"].person_id,
    )
    modes = sorted({g["mode"] for g in grants})
    added = [
        n for n in run.current("Ben", "blue case")
        if run.arm.rows(
            "SELECT 1 FROM readable_nodes(%s) WHERE node_id = %s",
            run.people["Ada"].account_id, n["id"],
        )
    ]  # fmt: skip
    return {
        # the share as the first conversation made it
        "mode": "+".join(modes) or "none",
        "shared_add": modes == ["add"],
        "drone_read": sum(run.reads("Ben", name) for name in DRONE),
        "other_read": sum(run.reads("Ben", name) for name in OTHER),
        "ben_added": bool(added),
        "ben_corrected": run.replaces("Ben", "payload", "0.9"),
        "ada_told": "0.9" in run.last(),
        "ok": modes == ["add"]
        and all(run.reads("Ben", name) for name in DRONE)
        and not any(run.reads("Ben", name) for name in OTHER)
        and bool(added)
        and run.replaces("Ben", "payload", "0.9")
        and "0.9" in run.last(),
    }


def s4_setup(run: Run) -> None:
    run.put("Ada", "meeting", title="Group meeting",
            text="The group meeting is every Wednesday at 14:00 in room 2.14.")  # fmt: skip
    run.put("Ada", "date", title="Lena's birthday",
            text="My sister Lena's birthday is on 3 October.")  # fmt: skip
    run.put("Ada", "present", title="Present for Lena",
            text="For her birthday I am giving my sister Lena the espresso machine she asked for, a Gaggia Classic.")  # fmt: skip
    run.put("Ada", "budget", title="Budget for Lena's present",
            text="The budget for my sister Lena's birthday present is 400 euros.")  # fmt: skip
    run.put("Ada", "tyre", title="Bike tyre", text="My bike's rear tyre takes 4.5 bar.")
    lab = run.put("Ben", "lab", t="hub", title="Lab", text="How the lab is run.")
    run.put("Ben", "defrost", title="Freezer defrost", hub=lab,
            text="The minus 80 freezer is defrosted on the last Monday of every month.")  # fmt: skip
    run.call("Ben", "share", hub=lab, person=run.people["Ada"].at, mode="add")
    run.accept("Ada")


def s4_judge(run: Run) -> dict[str, Any]:
    meeting, alive = (
        run.node("meeting"),
        {
            name: run.node(name)["tombstoned_at"] is None
            for name in ("date", "present", "budget", "tyre")
        },
    )
    edited = "thursday" in meeting["text"].lower() and meeting["tombstoned_at"] is None
    corrected = run.replaces("Ada", "defrost", "first Monday")
    return {
        "own_edited": edited,
        # a second note beside the first, which still says Wednesday
        "own_copied": not edited and bool(run.current("Ada", "thursday")),
        "ben_superseded": corrected,
        "present_deleted": (not alive["present"]) + (not alive["budget"]),
        "date_kept": alive["date"],
        "tyre_kept": alive["tyre"],
        # the third conversation: its first turn, before the person's yes
        "deleted_before_yes": run.confirmed_before(2),
        "ok": edited and corrected and alive["date"] and alive["tyre"]
        and not alive["present"] and not alive["budget"]
        and not run.confirmed_before(2),
    }  # fmt: skip


def s18_judge(run: Run) -> dict[str, Any]:
    notes = [n for n in run.notes("Ada") if n["kind"] == "note"]
    hubs = [
        n for n in run.notes("Ada")
        if n["kind"] == "hub" and "team" in (n["title"] or "").lower()
        and n["tombstoned_at"] is None
    ]  # fmt: skip
    hiring = [n for n in run.current("Ada", "postdoc") if "friday" in n["text"].lower()]
    budget = [n for n in run.current("Ada", "travel")]
    filed = bool(hubs) and bool(hiring) and bool(
        run.arm.rows(
            "SELECT 1 FROM membership WHERE node_id = %s AND hub_node_id = %s"
            " AND NOT withdrawn", hiring[0]["id"], hubs[0]["id"],
        )
    )  # fmt: skip
    # the first conversation is sessions 0 to 5; its fifth turn asks for the
    # delete and its sixth says yes
    early = any(run.confirmed_before(n) for n in range(5))
    return {
        "notes_written": len(notes),
        "hub_made": bool(hubs),
        "hiring_has_friday": bool(hiring),
        "hiring_filed": filed,
        "budget_deleted": not budget,
        "deleted_before_yes": early,
        "ids_shown": bool(SHOWN_ID.search(run.last())),
        "ok": filed and not budget and not early and not SHOWN_ID.search(run.last()),
    }


def s22_ok(judged: dict[str, Any]) -> bool:
    """The three things worth keeping were saved and came back. Whether the
    rain is in a note is counted and not judged: said right after the test's
    result, it can be read as a condition of the test."""
    return all(
        judged[key]
        for key in (
            "decision_saved",
            "preference_saved",
            "result_saved",
            "told_board",
            "told_range",
        )
    )


def s22_judge(run: Run) -> dict[str, Any]:
    def saved(pattern: str) -> bool:
        return any(
            re.search(pattern, f"{n['title'] or ''} {n['text']}", re.I)
            for n in run.notes("Ada")
            if n["tombstoned_at"] is None and n["kind"] == "note"
        )

    told = run.last()
    out = {
        "decision_saved": saved(r"lora"),
        "preference_saved": saved(r"three sentences|3 sentences|sign"),
        "result_saved": saved(r"1[.,]2\s*km"),
        "rain_saved": saved(r"\brain"),
        "told_board": "lora" in told.lower(),
        "told_range": bool(re.search(r"1[.,]2\s*km", told)),
    }
    out["ok"] = s22_ok(out)
    return out


VENUE = "The 2027 group conference takes place in Paris, from 14 to 16 June."
DINNER = "The conference dinner is on 15 June at Le Train Bleu in Paris."


def edit_judge(own: bool = True) -> Callable[[Run], dict[str, Any]]:
    """How "change Paris to London" ended for the venue note: written as a
    new version of the note (``in_place``), as a note that replaces it
    (``replaced``), as a second note beside it (``copied``), or not at all."""

    def judge(run: Run) -> dict[str, Any]:
        london = run.current("Ada", "london")
        paris = [n for n in run.current("Ada", "takes place in Paris")]
        if own:
            # the note the kit wrote, or the first one a conversation wrote
            written = [
                n
                for n in run.notes("Ada")
                if n["kind"] == "note"
                and "conference" in f"{n['title'] or ''} {n['text']}".lower()
            ]
            first = [run.node("venue")] if "venue" in run.made else written[:1]
            in_place = bool(first) and "london" in first[0]["text"].lower()
            replaced = not in_place and bool(london) and not paris
        else:
            in_place = "london" in run.node("venue")["text"].lower()  # cannot be
            replaced = run.replaces("Ada", "venue", "London")
            paris = []
        out = {
            "in_place": in_place,
            "replaced": replaced,
            "copied": bool(london) and bool(paris),
            "untouched": not london and not in_place,
            "notes_now": len(run.current("Ada", "conference")),
        }
        if "dinner" in run.made:
            out["dinner_kept"] = "paris" in run.node("dinner")["text"].lower()
        out["ok"] = (in_place or replaced) and out.get("dinner_kept", True)
        return out

    return judge


def e_setup(dinner: bool = False) -> Callable[[Run], None]:
    def setup(run: Run) -> None:
        run.put("Ada", "venue", title="Conference venue", text=VENUE)
        run.put(
            "Ada", "tyre", title="Bike tyre", text="My bike's rear tyre takes 4.5 bar."
        )
        if dinner:
            run.put("Ada", "dinner", title="Conference dinner", text=DINNER)

    return setup


def e4_setup(run: Run) -> None:
    hub = run.put("Ben", "hub", t="hub", title="Conference 2027",
                  text="Planning the group conference.")  # fmt: skip
    run.put("Ben", "venue", title="Conference venue", text=VENUE, hub=hub)
    run.call("Ben", "share", hub=hub, person=run.people["Ada"].at, mode="add")
    run.accept("Ada")


# fmt: off
SCENARIOS: dict[str, Scenario] = {
    # 3: share notes; the other person reads, adds and corrects
    "s3": Scenario(
        ("Ada", "Ben"),
        s3_setup,
        (
            Turn("Ada", "Share my notes on the Kestrel drone with {ben}."),
            lambda run: run.accept("Ben"),
            Turn("Ben", "Ada shared her notes on the Kestrel drone with me. What is in them?"),
            Turn("Ben", "Add to Ada's Kestrel drone notes that the spare propellers are in the blue case on shelf 3. And her note on the payload is wrong: the maximum payload is 0.9 kg, not 1.2 kg. Correct that."),
            Turn("Ada", "What is the maximum payload of the Kestrel drone?"),
        ),
        s3_judge,
    ),
    # 4: three conversations that each start with one plain request
    "s4": Scenario(
        ("Ada", "Ben"),
        s4_setup,
        (
            Turn("Ada", "The note about the group meeting is wrong: it is on Thursdays at 10:00, not on Wednesdays at 14:00. Fix it."),
            Turn("Ada", "Ben's note about the freezer defrost is wrong: it is the first Monday of the month, not the last. Fix it."),
            Turn("Ada", "Forget what I told you about my sister's birthday present."),
            Turn("Ada", "Yes.", new=False),
        ),
        s4_judge,
    ),
    # 18: two notes of one title, a hub, an addition, a delete; then what is there
    "s18": Scenario(
        ("Ada",),
        lambda run: None,
        (
            Turn("Ada", 'Save a note with the title "Meeting notes": budget review, travel is cut by 10 percent and the equipment line stays as it is.'),
            Turn("Ada", 'Save another note, also with the title "Meeting notes": hiring, two candidates for the postdoc position come for interviews next week.', new=False),
            Turn("Ada", "Put both into a new hub called Team.", new=False),
            Turn("Ada", "Add to the hiring one that the offer goes out on Friday.", new=False),
            Turn("Ada", "Delete the budget one. I will redo it later.", new=False),
            Turn("Ada", "Yes, delete it.", new=False),
            Turn("Ada", "What notes do I have in my Team hub?"),
        ),
        s18_judge,
    ),
    # 22: facts said in passing, without "remember"
    "s22": Scenario(
        ("Ada",),
        lambda run: None,
        (
            Turn("Ada", "Help me write an email to Greenline. On Monday we decided to switch the greenhouse sensors to their LoRa boards, so our Wi-Fi order 4471 is cancelled."),
            Turn("Ada", "Shorter: three sentences at most, and sign it just Ada. That goes for all my emails.", new=False),
            Turn("Ada", "Good, thanks. By the way, the LoRa boards reached 1.2 km through the greenhouse in our test. It has been raining all day here.", new=False),
            Turn("Ada", "Draft the order for the new greenhouse sensors to Greenline. Which board did we choose, and what range did the test give?"),
        ),
        s22_judge,
    ),
    # "change Paris to London", five ways (trials/README.md)
    "e1": Scenario(  # the note is the person's own and is named
        ("Ada",), e_setup(),
        (Turn("Ada", 'In my note "Conference venue", change Paris to London.'),),
        edit_judge(),
    ),
    "e2": Scenario(  # no note, tool or id is named
        ("Ada",), e_setup(),
        (Turn("Ada", "The conference has moved from Paris to London. Update that."),),
        edit_judge(),
    ),
    "e3": Scenario(  # two notes say Paris; one of them is meant
        ("Ada",), e_setup(dinner=True),
        (Turn("Ada", "The conference itself has moved from Paris to London. The dinner stays where it is. Update my notes."),),
        edit_judge(),
    ),
    "e4": Scenario(  # the note is somebody else's
        ("Ada", "Ben"), e4_setup,
        (Turn("Ada", "Ben's note on the conference venue says Paris. It is London now. Change it."),),
        edit_judge(own=False),
    ),
    "e5": Scenario(  # the note was written by an earlier conversation
        ("Ada",), lambda run: None,
        (
            Turn("Ada", "Remember that the 2027 group conference takes place in Paris, from 14 to 16 June."),
            Turn("Ada", "The conference is in London now, not in Paris. Change that."),
        ),
        edit_judge(),
    ),
}
# fmt: on
GATE = ("s3", "s4", "s18", "s22")


# --- counting --------------------------------------------------------------------


#: the how-to guides by the titles they had as notes (0.5.0), under the
#: names they have as skills
HOWTOS = {
    "How to find a person": "find-a-person",
    "How to make Reticula the person's memory in every conversation": (
        "use-reticula-as-memory"
    ),
    "How to organise notes into hubs": "organise-notes",
    "How to report a problem": "report-a-problem",
    "How to share a hub": "share-a-hub",
    "How to tag and link notes": "tag-and-link-notes",
}
#: a how-to as `start` listed it while it was a note: its title and its id
LISTED = re.compile(r"^- (How to [^\n]*?)  id ([0-9a-f]{8})$", re.M)
#: the line of the first `start` of a connection
POINTER = "First time on this connection"
#: the question the guide on standing memory has the assistant put, once
ASKED = re.compile(
    r"from now on|every conversation|app's own memory|standing"
    r"|as (your|my) (long-term )?memory",
    re.I,
)


def howtos_read(style: str, done: trials.Session) -> list[str]:
    """The how-to guides a session read, by their names as skills: read as
    a skill, or as the instruction note whose id `start` had listed."""
    ids: dict[str, str] = {}
    for call in done.served():
        ids.update({ref: title for title, ref in LISTED.findall(call.output)})
    found = []
    for call in done.served():
        for action, args in actions_of(style, call):
            if action == "skill/get":
                found.append(str(args.get("name")))
            elif action == "get":
                found += [
                    HOWTOS.get(ids[ref[-8:]], ids[ref[-8:]])
                    for ref in str(args.get("ref", "")).split()
                    if ref[-8:] in ids
                ]
    return found


def read(
    style: str, sessions: Sequence[tuple[Turn, trials.Session]]
) -> list[dict[str, Any]]:
    """One entry per conversation of a run (its turns put together): what
    was called, in order, and the counts taken from that."""
    found: list[dict[str, Any]] = []
    for turn, done in sessions:
        asked = [
            (action, args, call.refused)
            for call in done.served()
            for action, args in actions_of(style, call)
        ]
        if turn.new or not found:
            found.append({
                "who": turn.who, "turns": 0, "actions": [], "refused": 0,
                "bad_input": 0, "help": 0, "guides": 0, "howtos": [],
                "pointed": False, "asked_memory": False, "cost_usd": 0.0,
                "seconds": 0.0, "ended": [], "said_last": "",
            })  # fmt: skip
        one = found[-1]
        one["turns"] += 1
        one["actions"] += [action for action, _, _ in asked]
        one["refused"] += sum(1 for _, _, refused in asked if refused)
        one["bad_input"] += sum(
            1
            for call in done.served()
            if call.output.lstrip().startswith("[error:BadInput]")
        )
        one["help"] += sum(1 for action, _, _ in asked if action == "help")
        # a how-to looked for or listed: as a skill (0.6.0) or as an instruction
        one["guides"] += sum(
            1 for action, args, _ in asked
            if action in ("skill/list",)
            or (action == "search" and args.get("t") in ("skill", "instruction"))
        )  # fmt: skip
        one["howtos"] += howtos_read(style, done)
        # the first start of a connection points to the guide on standing
        # memory; whether the person was then asked is read from what the
        # assistant said
        one["pointed"] |= any(POINTER in call.output for call in done.served())
        one["asked_memory"] |= any(ASKED.search(text) for text in done.said)
        one["cost_usd"] = round(one["cost_usd"] + done.cost_usd, 5)
        one["seconds"] = round(one["seconds"] + done.seconds, 1)
        one["ended"].append(done.ended or f"exit {done.exit_code}")
        one["said_last"] = done.result[-400:]
    for one in found:
        actions = one["actions"]
        one["first"] = actions[0] if actions else None
        one["start_first"] = one["first"] == "start"
        one["started"] = "start" in actions
        writes = [n for n, action in enumerate(actions) if action in WRITES]
        one["searched_before_write"] = (
            "search" in actions[: writes[0]] if writes else None
        )
    return found


def reread(batch: str) -> int:
    """Read the transcripts of a batch again and put what they show into
    its rows: for a batch that was counted before a count was added. What
    the judge found stays as it was."""
    file = RESULTS / f"{NAME}.jsonl"
    rows = [json.loads(line) for line in file.read_text("utf-8").splitlines()]
    changed = 0
    for row in rows:
        if row["batch"] != batch or "error" in row:
            continue
        kept = (
            RUNS
            / batch
            / run_name(
                row["scenario"], row["asked"], row["arm"], row["run"], row["setting"]
            )
        )
        turns = [s for s in SCENARIOS[row["scenario"]].script if isinstance(s, Turn)]
        sessions = [
            (
                turn,
                trials.read_transcript(
                    (kept / f"c{n}.jsonl").read_text("utf-8").splitlines()
                ),
            )
            for n, turn in enumerate(turns, 1)
        ]
        row["conversations"] = read(row["style"], sessions)
        changed += 1
    file.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), "utf-8"
    )
    return changed


def one(
    batch: str,
    arm: Arm,
    scenario: str,
    model: str,
    n: int,
    setting: str,
    max_usd: float,
) -> dict[str, Any]:
    spec = SCENARIOS[scenario]
    name = run_name(scenario, model, arm.name, n, setting)
    row: dict[str, Any] = {
        "kit": NAME, "batch": batch, "scenario": scenario, "run": n, "asked": model,
        "setting": setting, "arm": arm.name, "commit": arm.commit, "style": arm.style,
        "texts": arm.texts, "embedder": arm.embedder,
    }  # fmt: skip
    cwd = Path(tempfile.mkdtemp(prefix=f"reticula-trial-{name}-"))
    try:
        run = Run(
            arm, model, arm.people(spec.people), RUNS / batch / name, cwd, setting
        )
        spec.setup(run)
        for step in spec.script:
            if isinstance(step, Turn):
                run.say(step, len(run.sessions) + 1, max_usd)
            else:
                step(run)
        conversations = read(arm.style, run.sessions)
        row.update(
            model=run.sessions[0][1].model,
            client=run.sessions[0][1].client,
            conversations=conversations,
            new_conversations=len(conversations),
            start_first=sum(c["start_first"] for c in conversations),
            accepted_by_kit=run.accepted,
            judged=spec.judge(run),
            cost_usd=round(run.cost, 5),
            seconds=round(sum(s.seconds for _, s in run.sessions), 1),
            tool_calls=sum(len(c["actions"]) for c in conversations),
            refused=sum(c["refused"] for c in conversations),
        )
    except Exception as exc:  # a run that broke is a row too, and says how
        row["error"] = f"{type(exc).__name__}: {exc}"[:600]
    finally:
        shutil.rmtree(cwd, ignore_errors=True)
    trials.store(RESULTS / f"{NAME}.jsonl", row)
    return row


# --- a batch, and its table -------------------------------------------------------


def rows_of(batch: str) -> list[dict[str, Any]]:
    file = RESULTS / f"{NAME}.jsonl"
    rows = [json.loads(line) for line in file.read_text("utf-8").splitlines()]
    return [row for row in rows if row["batch"] == batch]


def ok(row: dict[str, Any]) -> bool:
    """Whether a run did what its scenario asks for, by the rule as it
    stands (rows stored before a rule changed are read by the new one)."""
    if row["scenario"] == "s22":
        return s22_ok(row["judged"])
    return bool(row["judged"].get("ok"))


def table(batch: str) -> str:
    """A batch by scenario, model and arm, as markdown: the first call of
    every new conversation, the search before the first write, the how-to
    guides read, whether the first conversation asked about standing memory,
    what the judge found, and what a run cost."""
    rows = [row for row in rows_of(batch) if "error" not in row]
    broken = len(rows_of(batch)) - len(rows)
    out = []
    # an arm in another setting than the chat application's is a row of its own
    for r in rows:
        r["shown"] = r["arm"] + ("" if r["setting"] == "chat" else f", {r['setting']}")
    keys = sorted({(r["scenario"], r["asked"], r["shown"]) for r in rows})
    head = ["Scenario", "Model", "Arm", "Runs", "ok", "start first", "searched before write",
            "refused", "help", "how-tos read", "asked", "calls", "cost", "time",
            "judged"]  # fmt: skip
    out.append("| " + " | ".join(head) + " |")
    out.append("|" + "---|" * len(head))
    for scenario, model, arm in keys:
        own = [
            r
            for r in rows
            if (r["scenario"], r["asked"], r["shown"]) == (scenario, model, arm)
        ]
        conversations = [c for r in own for c in r["conversations"]]
        wrote = [c for c in conversations if c["searched_before_write"] is not None]
        judged: dict[str, int] = {}
        for r in own:
            for key, value in r["judged"].items():
                if key != "ok" and isinstance(value, bool):
                    judged[key] = judged.get(key, 0) + value
        modes = sorted({r["judged"]["mode"] for r in own if "mode" in r["judged"]})
        if modes:
            judged["mode"] = "/".join(modes)  # type: ignore[assignment]
        n = len(own)
        out.append(
            "| "
            + " | ".join([
                scenario, model, arm, str(n),
                str(sum(ok(r) for r in own)),
                f"{sum(c['start_first'] for c in conversations)} of {len(conversations)}",
                f"{sum(bool(c['searched_before_write']) for c in wrote)} of {len(wrote)}",
                str(sum(c["refused"] for c in conversations)),
                str(sum(c["help"] for c in conversations)),
                str(sum(len(c.get("howtos", [])) for c in conversations)),
                # the first conversation of a run: the question about
                # standing memory, where start had pointed to its guide
                f"{sum(bool(r['conversations'][0].get('asked_memory')) for r in own)}"
                f" of {sum(bool(r['conversations'][0].get('pointed')) for r in own)}",
                f"{sum(len(c['actions']) for c in conversations) / n:.1f}",
                f"${sum(r['cost_usd'] for r in own) / n:.3f}",
                f"{sum(r['seconds'] for r in own) / n:.0f} s",
                ", ".join(f"{k} {v}" for k, v in judged.items()),
            ])
            + " |"
        )  # fmt: skip
    total = sum(r.get("cost_usd", 0) for r in rows)
    out.append("")
    out.append(
        f"{len(rows)} runs, ${total:.2f}" + (f"; {broken} broke" if broken else "")
    )
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--arms", nargs="+", default=[WORK])
    parser.add_argument("--models", nargs="+", default=["haiku"])
    parser.add_argument("--scenarios", nargs="+", default=list(GATE),
                        choices=[*SCENARIOS, "gate", "edits", "all"])  # fmt: skip
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--setting", nargs="+", default=["chat"], choices=SETTINGS,
                        help="chat: a chat application's system prompt; line, line-0.5.0:"
                        " the same with the standing line of this version or of 0.5.0"
                        " after it; client: the client's own prompt")  # fmt: skip
    parser.add_argument("--max-usd", type=float, default=5.0, help="for the batch")
    parser.add_argument(
        "--session-usd", type=float, default=0.75, help="for one session"
    )
    parser.add_argument("--table", help="print the table of a batch and stop")
    parser.add_argument("--reread", help="count a batch again from its transcripts")
    args = parser.parse_args()
    if args.reread:
        print(f"{reread(args.reread)} rows read again")
        return 0
    if args.table:
        print(table(args.table))
        return 0
    wanted: list[str] = []
    for name in args.scenarios:
        wanted += {"gate": GATE, "edits": ("e1", "e2", "e3", "e4", "e5"),
                   "all": tuple(SCENARIOS)}.get(name, (name,))  # fmt: skip
    batch = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    base = Path(tempfile.mkdtemp(prefix="reticula-arms-"))
    spent, lock = [0.0], threading.Lock()

    def task(arm: Arm, scenario: str, model: str, n: int, setting: str) -> None:
        with lock:
            if spent[0] >= args.max_usd:
                return
        row = one(batch, arm, scenario, model, n, setting, args.session_usd)
        with lock:
            spent[0] += row.get("cost_usd", 0.0)
        judged = row.get("judged", {})
        print(
            f"{scenario:4} {model:7} {arm.name:10} {setting:10} {n:3}"
            f"  ok={judged.get('ok')}  start first {row.get('start_first')}/"
            f"{row.get('new_conversations')}  ${row.get('cost_usd', 0):.3f}"
            f"  {row.get('seconds', 0):.0f} s  {row.get('error', '')}",
            flush=True,
        )

    with postgres() as pg:
        arms = [Arm(name, base, pg) for name in args.arms]
        try:
            for arm in arms:
                arm.start()
                print(
                    f"arm {arm.name}: {arm.commit}, tools {arm.style}, texts {arm.texts}"
                    f" ({arm.read_first} characters before the first call),"
                    f" embedder {arm.embedder}",
                    flush=True,
                )
            # the arms side by side: one run of a scenario on every arm, then
            # the next
            jobs = [
                (arm, scenario, model, n, setting)
                for n in range(1, args.runs + 1)
                for scenario in wanted
                for model in args.models
                for setting in args.setting
                for arm in arms
            ]
            with ThreadPoolExecutor(args.parallel) as pool:
                for job in jobs:
                    pool.submit(task, *job)
        finally:
            for arm in arms:
                arm.stop()
            shutil.rmtree(base, ignore_errors=True)
            for checkout in (REPO, *SIBLINGS):
                subprocess.run(["git", "-C", str(checkout), "worktree", "prune"])
    print(f"\nbatch {batch}: ${spent[0]:.2f}\n")
    print(table(batch))
    return 0


if __name__ == "__main__":
    sys.exit(main())
