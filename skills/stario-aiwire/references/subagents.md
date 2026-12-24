# Sub-agents and child sessions

Keep sub-agents plain Python: every agent (main or child) is one saved conversation
(`id -> list[ai.Message]`) in SQLite, persisted with `ai.dumps` and `ai.loads`.
Expose delegation to the main model as bound methods wrapped with `ai.tool`:

- **Isolated context:** each child gets its own history, system prompt, model, and tools.
- **Parallel fan-out:** `ai.call_tools` runs parallel tool calls with `asyncio.gather`.
- **Back-and-forth:** `send(session_id, message)` loads the child history, runs one more
  turn, and saves it again. Thinking signatures and vendor state stay intact.
- **Background and watch:** `spawn` starts an `app.create_task` task (tracked by Stario)
  and returns the session id; `on_step` (sync or async) reports each step live (save
  progress, or publish to a `Relay`).
- **One budget:** share one `prices.Tally` and `tracer=` across parent and child providers.

Table:

```sql
CREATE TABLE IF NOT EXISTS agent_sessions (
    id TEXT PRIMARY KEY,
    parent_id TEXT NOT NULL,
    history TEXT NOT NULL
);
```

```python
# app/subagents.py
import asyncio
import inspect
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import stario_aiwire as ai
from litewriter import LiteWriter, Tx
from stario import App


@dataclass(frozen=True, slots=True)
class SessionRow:
    history: str


def save_session(tx: Tx, session_id: str, parent_id: str, history: str) -> None:
    tx.execute(
        "INSERT INTO agent_sessions (id, parent_id, history) VALUES (:id, :parent, :history) "
        "ON CONFLICT(id) DO UPDATE SET history = excluded.history",
        id=session_id,
        parent=parent_id,
        history=history,
    )


@dataclass(slots=True)
class SubAgents:
    app: App
    model: ai.Model
    db: LiteWriter
    tools: list[ai.Tool]
    parent_id: str = "main"
    on_step: Callable[[str, ai.Reply], Awaitable[None] | None] = lambda sid, reply: None
    _tasks: dict[str, asyncio.Task[ai.Run]] = field(default_factory=dict, repr=False)
    _locks: dict[str, asyncio.Lock] = field(default_factory=dict, repr=False)

    def _lock_for(self, sid: str) -> asyncio.Lock:
        lock = self._locks.get(sid)
        if lock is None:
            lock = self._locks[sid] = asyncio.Lock()
        return lock

    async def _notify(self, sid: str, reply: ai.Reply) -> None:
        result = self.on_step(sid, reply)
        if inspect.isawaitable(result):
            await result

    async def _turn(self, sid: str, prompt: str, *, require_existing: bool = False) -> ai.Run:
        async with self._lock_for(sid):
            row = self.db.one(
                "SELECT history FROM agent_sessions WHERE id = :id",
                SessionRow,
                id=sid,
            )
            if row is None and require_existing:
                raise ValueError(f"unknown session {sid!r}")
            history = ai.loads(row.history) if row is not None else []
            history.append(ai.user(prompt))
            run = await self.model.run(
                history,
                tools=self.tools,
                on_step=lambda reply: self._notify(sid, reply),
            )
            await self.db.write(save_session, sid, self.parent_id, ai.dumps(run.messages))
            return run

    async def spawn(self, prompt: str) -> str:
        """Start a sub-agent in the background and return its session id.

        Args:
            prompt: The task for the sub-agent.
        """
        sid = f"sub_{uuid.uuid4().hex[:12]}"
        self._tasks[sid] = self.app.create_task(self._turn(sid, prompt))
        return sid

    async def wait(self, session_id: str) -> str:
        """Wait for a background sub-agent to finish and return its reply.

        Args:
            session_id: The id returned by spawn.
        """
        task = self._tasks.pop(session_id, None)
        if task is None:
            raise ValueError(f"no active task for {session_id!r}")
        return (await task).text

    async def send(self, session_id: str, message: str) -> str:
        """Send a follow-up message to an existing sub-agent session and wait.

        Args:
            session_id: The child session id.
            message: The follow-up instruction.
        """
        task = self._tasks.pop(session_id, None)
        if task is not None:
            try:
                await task
            except Exception:
                pass
        return (await self._turn(session_id, message, require_existing=True)).text

    def as_tools(self) -> list[ai.Tool]:
        return [ai.tool(self.spawn), ai.tool(self.send), ai.tool(self.wait)]
```

Rules:

- Mix vendors freely: run the parent on Claude Opus and children on Gemini Flash or GPT mini.
- Save after each turn with `ai.dumps(run.messages)`. A lock serializes turns per `session_id`.
- Test offline with `stario_aiwire.testing.fake`: pass separate fakes for parent and child,
  and script `call("spawn", ...)`, `call("wait", ...)`, and `call("send", ...)`.
- Do not add a framework runner or checkpointer: one SQLite table keeps history inspectable,
  forkable (`history[:n]`), and migratable with plain SQL.
