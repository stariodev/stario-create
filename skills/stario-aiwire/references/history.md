# A saved conversation, and a tool that waits for a yes

Checked against stario-aiwire 0.3.0.

- `ai.dumps(messages) -> str` writes a conversation as JSON; keep it in one SQLite `TEXT`
  column. `ai.loads(text) -> list[ai.Message]` reads it back. Nothing is lost: thinking
  signatures, tool calls and vendor blocks stay, so the next request is byte for byte
  what it would have been. Save the whole history, never only its text.
- One turn can ask for several tools: run the safe ones at once (`ai.call_tools(safe, tools)`)
  and keep the others pending until the user answers.
- `ai.pending_calls(messages) -> list[ai.ToolCall]`: the tool calls of the last assistant
  message that no `ToolResult` answers yet. A resumed loop runs them, or asks about them.
- A tool with a side effect (a refund, an email, a delete) waits for a person's yes. The
  streamed loop stops at its call and saves the history; the page shows Yes and No, each a
  route with the call id. Yes runs the call with `ai.call_tools([call], tools)`; No sends
  an error result the model reads. When no call is pending, the loop goes on.
- Results for one assistant turn go in one user message: add each to it.

A table `chats (id INTEGER PRIMARY KEY, history TEXT NOT NULL)` in `schema`, then:

```python
# app/urls.py (add)
DECIDE = Route("POST /chats/{chat}/calls/{call}/{answer}")
```

```python
# app/pages/refunds.py
from dataclasses import dataclass

import stario_aiwire as ai
from litewriter import LiteWriter, Tx
from stario import App, Context, Writer, h
from stario.datastar import SSE, at, data
from stario.markup import HtmlElement

from app.urls import DECIDE


@dataclass(frozen=True, slots=True)
class Chat:
    history: str


def save(tx: Tx, chat: int, history: str) -> None:
    tx.execute("UPDATE chats SET history = :h WHERE id = :id", h=history, id=chat)


def with_result(history: list[ai.Message], result: ai.Part) -> None:
    """Add a tool result to the user message after the call, or start that message."""
    last = history[-1]
    if last.role == "user" and all(isinstance(p, ai.ToolResult) for p in last.parts):
        history[-1] = ai.user(*last.parts, result)
    else:
        history.append(ai.user(result))


@dataclass(frozen=True, slots=True)
class RefundDesk:
    model: ai.Model
    db: LiteWriter

    def refund(self, order_id: str) -> str:
        """Refund an order in full.

        Args:
            order_id: The order id, like A-1001.
        """
        return f"{order_id}: refunded"

    def register(self, app: App) -> None:
        app.add(DECIDE, self.decide)

    async def turns(self, c: Context, sse: SSE, chat: int, history: list[ai.Message]) -> None:
        """The streamed loop. It stops when the model asks for a refund."""
        tools = [ai.tool(self.refund)]
        for _ in range(10):
            async with self.model.stream(history, tools=tools) as s:
                async for text in c.alive(s.text()):
                    sse.patch_elements(h.Span(text), mode="append", selector="#answer")
            history.append(s.reply.message)
            await self.db.write(save, chat, ai.dumps(history))
            if s.reply.stop == "pause":
                continue
            if s.reply.stop != "tool_calls":
                return
            sse.patch_elements(questions(chat, s.reply.tool_calls))
            return

    async def decide(self, c: Context, w: Writer) -> None:
        chat, call_id = int(c.match.params["chat"]), c.match.params["call"]
        row = self.db.one("SELECT history FROM chats WHERE id = :id", Chat, id=chat)
        history = ai.loads(row.history) if row else []
        call = next((p for p in ai.pending_calls(history) if p.id == call_id), None)
        if call is None:
            w.text("not found", status=404)
            return
        if c.match.params["answer"] == "yes":
            result = (await ai.call_tools([call], [ai.tool(self.refund)])).parts[0]
        else:
            result = ai.ToolResult(call.id, "The user said no.", is_error=True, name=call.name)
        with_result(history, result)
        await self.db.write(save, chat, ai.dumps(history))
        sse = SSE(w)
        sse.remove(f"#call-{call.id}")
        if not ai.pending_calls(history):
            await self.turns(c, sse, chat, history)


def questions(chat: int, calls: list[ai.ToolCall]) -> HtmlElement:
    return h.Div(
        {"id": "questions"},
        *[
            h.P(
                {"id": f"call-{call.id}"},
                f"Refund {call.arguments.get('order_id')}? ",
                h.Button(data.on("click", at.post(DECIDE.href(chat, call.id, "yes"))), "Yes"),
                h.Button(data.on("click", at.post(DECIDE.href(chat, call.id, "no"))), "No"),
            )
            for call in calls
        ],
    )
```

The first question makes the row (`INSERT INTO chats (history) VALUES (:h) RETURNING id`
with `ai.dumps([ai.user(question)])`), then calls `turns`. A test scripts the call with a
known id: `refund = call("refund", order_id="A-1")`, `vendor.add(refund, "Done.")`, posts
the question, then posts `DECIDE.href(1, refund.id, "yes")` and reads `vendor.last`.
