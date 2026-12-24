# Jobs and scripts, batches, MCP, tracing

Checked against stario-aiwire 0.4.0.

## Sync API (a job, a script, a CLI command)

- `from stario_aiwire import sync`. One event loop runs on a thread for the process; every
  call goes there, so results, errors and options are the async API's.
- `sync.connect("vendor:model", settings=None, **options)` returns a `sync.SyncModel` that
  owns its provider: use `with`, or call `model.close()`. `settings` holds the provider
  function's keywords: `settings={"api": "anthropic"}` for Databricks' Claude 5.5. `sync.wrap(model)` wraps an
  async `ai.Model` built elsewhere (its provider stays open).
- `SyncModel` has `generate`, `extract`, `run`, `stream`, `batch`, `count_tokens`, `embed`, `image`,
  `transcribe`, `speak`, `request`, `with_options`; each takes what the async call takes
  (`system=`, `max_tokens=`, `output=`, `tools=`...). `model.model` is the async model.
- `with model.stream(prompt) as s: for text in s.text(): ...`; then `s.reply`.
- Never inside an `async def`: a Stario handler and bootstrap use the async API.
- A forked worker (gunicorn, Celery) builds its providers after the fork.

```python
# app/summarise.py
"""`uv run python -m app.summarise`: a title for each note that has none."""

from dataclasses import dataclass

from stario_aiwire import sync


@dataclass(frozen=True, slots=True)
class Titles:
    model: sync.SyncModel

    def title(self, text: str) -> str:
        reply = self.model.generate(f"A five-word title for:\n\n{text}", max_tokens=30)
        return reply.text.strip()


def main() -> None:
    with sync.connect("anthropic:claude-haiku-5-5", system="Answer with the title only.") as m:
        print(Titles(m).title("Soup: boil water, add leeks, wait."))


if __name__ == "__main__":
    main()
```

```python
# tests/test_summarise.py
from stario_aiwire import sync
from stario_aiwire.testing import fake

from app.summarise import Titles


def test_a_title_from_the_model():
    vendor = fake("  Leek soup in ten minutes ")
    titles = Titles(sync.wrap(vendor.model("fake")))
    assert titles.title("Soup...") == "Leek soup in ten minutes"
    assert vendor.last["max_tokens"] == 30
```

A long job inside the app (a thousand summaries) is a background task on the async API,
with `asyncio.gather` under the provider's `max_concurrency`.

## Batches (half the price, answered within 24 hours)

- `batch = await model.batch({"n1": prompt1, "n2": prompt2}, output=None)`;
  `batch = await provider.batches.wait(batch, poll=30.0, timeout=None)`.
- `async for r in provider.batches.results(batch, output=T):` gives `r.key`, `r.outcome`
  (`"succeeded"`, `"errored"`, `"cancelled"`, `"expired"`), `r.reply`, `r.error`, `r.raw`.
- `provider.batches.create({key: model.request(...)})`, `.get(batch)`, `.cancel(batch)`.
  `Batch`: `id`, `state` (`"running"`, `"done"`, `"failed"`...), `state_raw`, `counts`.
- Anthropic, OpenAI and Gemini only (the cloud hosts raise `UnsupportedError`). Batch
  usage does not reach `on_usage`.

## MCP servers

- `from stario_aiwire import mcp`; `async with mcp.connect(url, headers={...}) as server:`
  (Streamable HTTP), or `mcp.stdio(["uvx", "mcp-server-fetch"], env={...})`: a child
  process that gets `PATH`, `HOME`, a few safe vars and `env`, never the app's keys.
- `await server.tools(prefix="", only=None, refresh=False)` returns `Tool`s for `tools=`.
- `await server.call(name, {...})` returns a `CallResult` (`text`, `content`, `is_error`,
  `structured`). Also `resources()`, `read_resource(uri)`, `prompts()`, `get_prompt(name)`.
- Errors: `mcp.MCPError` (`code`, `method`, `status`), `mcp.SessionExpiredError`.

## Tracing

- `tracer=` on a provider takes an OpenTelemetry tracer: one span per call with the GenAI
  attributes (model, tokens, finish reason, `error.type`), no prompt or answer text.
