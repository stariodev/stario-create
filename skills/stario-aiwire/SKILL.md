---
name: stario-aiwire
description: AI model calls from a Stario app with stario-aiwire (Claude, GPT, Gemini, Bedrock, Vertex, Azure, Databricks, OpenAI-compatible hosts) - a streamed answer, tools, typed output, embeddings, images, speech, costs, offline tests. Use when a page or job calls an AI model, never a vendor SDK.
---

# AI model calls

`stario-aiwire` sends each vendor's own REST request through Stario's HTTP client.
`uv add stario-aiwire`; `import stario_aiwire as ai`. Open one provider per vendor in
bootstrap; keep its models on a small class with the calls the pages need.

The provider rule: tests replace all of `provider()` with `vendor.like`, which keeps
keywords (`on_usage=`, `middleware=`, `token=`) and drops positional values. So
`provider()` passes `**settings` on; bootstrap gives per-app values as keywords.

```python
# app/assistant.py
from dataclasses import dataclass
from typing import Any

import stario_aiwire as ai
from litewriter import LiteWriter

from app.data import list_bookmarks

SYSTEM = "Answer from the saved bookmarks. Use the tools."


def provider(api_key: str, **settings: Any) -> ai.Provider:
    """Bootstrap opens it; the tests replace it with `vendor.like`."""
    return ai.anthropic(api_key, **settings)


@dataclass(frozen=True, slots=True)
class Assistant:
    model: ai.Model
    db: LiteWriter

    def search_bookmarks(self, q: str) -> str:
        """Find saved bookmarks whose title contains a word.

        Args:
            q: One word to look for in the titles.
        """
        rows, _ = list_bookmarks(self.db, q, 1)
        return "\n".join(f"{b.title}: {b.url}" for b in rows) or "No bookmark matches."

    def tools(self) -> list[ai.Tool]:
        """A tool has type hints and a docstring; a method reaches the data."""
        return [ai.tool(self.search_bookmarks)]
```

Config fields: `anthropic_api_key: str = ""` (reads `ANTHROPIC_API_KEY`), `ai_model: str =
"claude-opus-5-5"`. In bootstrap, inside the `LiteWriter` block:

```python
async with provider(config.anthropic_api_key, timeout=120) as claude:
    model = claude.model(config.ai_model, effort="medium", system=SYSTEM)
    ChatPage(Assistant(model, db)).register(app)
    yield
```

## A streamed answer with tools

```python
# app/urls.py (add)
CHAT = Route("GET /chat")
ASK = Route("POST /chat")
```

```python
# app/pages/chat.py
from dataclasses import dataclass
from typing import TypedDict

import stario_aiwire as ai
from stario import App, Context, Writer, h
from stario.datastar import SSE, at, data, read_signals
from stario.http.client import ClientError

from app.assistant import Assistant
from app.layout import page
from app.urls import ASK, CHAT


class Question(TypedDict):
    question: str


@dataclass(frozen=True, slots=True)
class ChatPage:
    assistant: Assistant

    def register(self, app: App) -> None:
        app.add(CHAT, self.show)
        app.add(ASK, self.ask)

    async def show(self, c: Context, w: Writer) -> None:
        w.html(
            page(
                "Chat",
                h.Main(
                    data.signals({"question": "", "_error": ""}),
                    h.Form(
                        data.on("submit", at.post(ASK.href()), prevent=True),
                        h.Input(data.bind("question")),
                        h.Button({"type": "submit"}, "Ask"),
                    ),
                    h.P({"role": "alert"}, data.show("$_error"), data.text("$_error")),
                    h.Div({"style": "white-space: pre-wrap"}, h.Div({"id": "answer"})),
                ),
            )
        )

    async def ask(self, c: Context, w: Writer) -> None:
        question = (await read_signals(c.req, Question))["question"].strip()
        sse = SSE(w)
        if not question:
            sse.patch_signals({"_error": "Write a question."})
            return
        sse.patch_elements(h.Div({"id": "answer"}))
        sse.patch_signals({"question": "", "_error": ""})
        tools = self.assistant.tools()
        history: list[ai.Message] = [ai.user(question)]
        try:
            for _ in range(10):
                async with self.assistant.model.stream(history, tools=tools) as s:
                    async for text in c.alive(s.text()):
                        sse.patch_elements(h.Span(text), mode="append", selector="#answer")
                history.append(s.reply.message)
                if s.reply.stop == "pause":  # a server tool paused: send it back
                    continue
                if s.reply.stop != "tool_calls":
                    break  # "end", "max_tokens", "cancelled" (the tab closed)
                history.append(await ai.call_tools(s.reply.tool_calls, tools))
        except ai.AIWireError, ClientError, TimeoutError:
            sse.patch_signals({"_error": "The assistant does not answer. Try again soon."})
```

- A closed tab ends `c.alive`; the block's end stops the request (`stop == "cancelled"`).
- No stream: `await model.generate(prompt)`, `await model.run(prompt, tools=tools)` (this
  loop), `await model.extract(T, prompt)` (a dataclass).
- A tool with a side effect (a refund) waits for a person's yes: save the history with
  `ai.dumps`, ask, and resume with `ai.loads` and `ai.pending_calls` (`references/history.md`).

## Tests, offline

`fake(*script, wire=...)` is a provider with an in-memory vendor that plays one script
item per request. `wire` is the app's: `"anthropic"` (default), `"openai"`, `"chat"` (Chat
Completions hosts, Databricks' default), `"gemini"`. Autouse it: no key, no network:

```python
# tests/conftest.py (add; the imports go to the top)
import pytest
from stario_aiwire.testing import fake


@pytest.fixture(autouse=True)
def vendor(monkeypatch):
    scripted = fake()
    monkeypatch.setattr("app.main.provider", scripted.like)
    return scripted
```

```python
# tests/test_chat.py
import re

from stario_aiwire.testing import call


def streamed(text: str) -> str:
    return "".join(re.findall(r"<span>(.*?)</span>", text))


async def test_the_answer_streams_into_the_page(client, vendor):
    vendor.add("Rome is warmer.")
    r = await client.post("/chat", json={"question": "Oslo or Rome?"})
    assert streamed(r.text) == "Rome is warmer."
    assert vendor.last["messages"][-1]["content"] == "Oslo or Rome?"


async def test_tools_run_between_streamed_turns(client, vendor):
    vendor.add(("Let me look.", call("search_bookmarks", q="stario")), "None yet.")
    r = await client.post("/chat", json={"question": "Any Stario links?"})
    assert streamed(r.text) == "Let me look.None yet."
    result = vendor.last["messages"][-1]["content"][0]  # Anthropic's wire, the default
    assert (result["type"], result["content"]) == ("tool_result", "No bookmark matches.")
```

## Rules

- No vendor SDK, LiteLLM or httpx. A field the library lacks goes in `extra={...}`.
- A missing key raises `ai.AIWireError` at startup; `request` needs any key
  (`ANTHROPIC_API_KEY=x`). A misspelled option raises `TypeError`; an option the vendor
  lacks, `ai.UnsupportedError` (Anthropic has no `temperature`).
- User text goes in user messages, never in `system=`. A model answer is untrusted text:
  render it with `h.*` (escaped), never `SafeString`.
- A plain page lets the error reach one `catch_errors(ai.AIWireError, ClientError,
  TimeoutError, respond=...)` middleware, as in skill `stario-outside-api`.

## More

- `references/api.md`, `references/parts.md`: calls, options, results, tools, errors.
- `references/vendors.md`, `references/clouds.md`: keys, credentials, what each offers.
- `references/testing.md`, `references/wires.md`: `like`, script items, request bodies.
- `references/history.md`: a saved conversation; a tool that waits for a yes.
- `references/costs.md`: usage, prices, spend cap, limits, fallback.
- `references/media.md`: images, speech, transcripts, uploads, vectors.
- `references/jobs.md`: sync API (jobs, scripts), batches, MCP, tracing.
