# Tests with the fake vendor

Checked against stario-aiwire 0.3.0. `from stario_aiwire.testing import call, error, fake,
turn, vector`. Request paths and bodies per wire: `references/wires.md`.

## The fake and `like`

- `fake(*script, wire="anthropic", chunk=8, models=("fake",), **settings)` returns a
  `FakeProvider`: a real `Provider` whose vendor is a Stario app in memory. No key, no
  network; `max_retries=0`; a call that waits 10 s fails (`timeout`, `stream_timeout`).
- `vendor.like(*args, **kwargs)` stands in for any provider function: `anthropic(key)`,
  `databricks()`, `bedrock(region=...)`, a factory that takes your Config. It ignores
  positional arguments, keys, regions, hosts and projects; it applies the connection
  settings (`on_usage`, `middleware`, `attempt_middleware`, `headers`, `max_concurrency`,
  ...); `token=` becomes the `authorization: Bearer ...` header. Every provider it makes
  plays the same script and records into the same `vendor.requests`.
- No credentials in tests: `like` never reads a key, a token or a cloud chain.
- So `provider()` takes `**settings` and passes them on, and bootstrap passes per-app
  values as keywords: `provider(key, on_usage=tally, middleware=[tally.guard()])`,
  `provider(token=user_token.get)`. A setting written inside the function never reaches
  the fake.
- `wire=` must match the app's vendor; `like` speaks that wire, not the host's quirks:
  - `"anthropic"` (default): `anthropic`, `bedrock`, `vertex(publisher="anthropic")`,
    `azure_anthropic`, `databricks(api="anthropic")`.
  - `"openai"` (Responses): `openai`, `azure`, `databricks(api="responses")`.
  - `"chat"` (Chat Completions): `openai(api="chat")`, `groq`, `mistral`, `openrouter`,
    `ollama`, `compatible`, `databricks()` (its default route).
  - `"gemini"`: `gemini`, `vertex()`, `databricks(api="gemini")`.

Two provider functions (two vendors, or a user's and the app's own): one fake each.

```python
# tests/conftest.py (add; the imports go to the top)
@pytest.fixture(autouse=True)
def embedder(monkeypatch):
    """A second provider function, `embed_provider`, gets its own fake."""
    scripted = fake(wire="openai")
    monkeypatch.setattr("app.main.embed_provider", scripted.like)
    return scripted
```

## Script items

- The script is one queue for every kind of call (chat, stream, embed, image, speech,
  transcription), played in order.
- Chat calls take the next item: a `str` (the text); a `dict` or `list` (its JSON as the
  text: `extract`); `call("name", arg=1)` (a tool call); a tuple of those (one reply);
  `error(status, message="scripted error", kind=None, retry_after=None)`; `turn(text=None,
  thinking=None, calls=(), stop=None, usage=None, blocks=(), images=())`; a function of the
  request that returns one of these. An empty script answers 500 (`ai.ServerError`).
- `error(429)` raises `ai.RateLimitError`; `error(529)` `ai.OverloadedError`.
- `turn(stop="refusal")` makes `extract` raise `RefusalError`; `turn(usage=ai.Usage(input=900,
  output=40))` is the reply's usage (else an estimate).
- Media (`"openai"`, `"chat"`, `"gemini"`): an `ai.Image` or a list of them plays an
  `image()` call, `bytes` a `speak()` call, a `str` a `transcribe()` call. A media call
  takes the next item only when it is of its kind; else it answers a default:
  `testing.PIXEL` (a 1x1 PNG), a few bytes of silence, `testing.DEFAULT_TRANSCRIPT`. On
  Gemini, images and speech come from the chat route, so the next item plays there.
- Embeddings: each text gets `vector(text, dimensions=8)`. The same text always gives the
  same vector, so two equal texts have a similarity of 1.
- `vendor.add(*items)` queues more. `vendor.requests` and `vendor.last` are `Received`: a
  dict of the JSON body with `.method`, `.path`, `.query`, `.headers`, `.body`.

```python
# tests/test_assistant.py
from litewriter import LiteWriter
from stario_aiwire.testing import call, error, fake

from app.assistant import Assistant
from app.data import schema


async def test_a_vendor_error_shows_a_notice(client, vendor):
    vendor.add(error(529, "overloaded"))
    r = await client.post("/chat", json={"question": "Hi"})
    assert "does not answer" in r.text


async def test_run_calls_the_tool_then_answers(tmp_path):
    vendor = fake(call("search_bookmarks", q="x"), "Nothing saved yet.", wire="openai")
    async with LiteWriter(tmp_path / "t.sqlite3", schema=schema) as db:
        assistant = Assistant(vendor.model("fake"), db)
        run = await assistant.model.run("Any links?", tools=assistant.tools())
    assert (run.text, run.steps) == ("Nothing saved yet.", 2)
    assert vendor.last["input"][-1]["output"] == "No bookmark matches."
```

## A route the fake does not script

`Canned` records requests and plays queued answers: `Answer(status=200, json=None,
sse=None, headers={}, raw=None)`, `sse(*events, done=False)`, or a dict (JSON). Use it only
for a route the fake does not answer, reached with `provider.send`:

```python
# tests/test_files.py
import stario_aiwire as ai
from stario_aiwire.testing import Canned


async def test_a_route_the_fake_does_not_script():
    vendor = Canned().add({"data": [{"id": "file-1"}]})
    async with ai.openai("test-key", transport=vendor.transport) as openai:
        r = await openai.send(ai.Request("GET", "/files"))
    assert r.json()["data"][0]["id"] == "file-1"
    assert vendor.last.path == "/v1/files"
```
