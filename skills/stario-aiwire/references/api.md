# Providers, models, calls, results

Checked against stario-aiwire 0.5.0 (Python 3.14+, Stario 6.0+). `import stario_aiwire as ai`.

## Provider

- `ai.Provider`: connection to one vendor (a Stario `Client`, HTTP/2). Open with
  `async with` in bootstrap.
- `provider.model(name, **options)` returns an `ai.Model` (name and defaults); all models
  on one provider share its connection. `async with` on a `Model` requires `ai.connect(...)`
  (use `async with provider:` for `provider.model(...)`).
- Provider settings: `headers=`, `params=`, `middleware=` (once per call),
  `attempt_middleware=` (per attempt, inside retries), `timeout=600`, `stream_timeout=None`,
  `stall_timeout=None`, `max_retries=2`, `max_response_bytes=64 MiB`, `transport=`,
  `shared=None`, `on_usage=` (`(model: str, usage: ai.Usage)`, sync or async),
  `max_concurrency=None`, `tokens_per_minute=None`, `tracer=None`.
- `await provider.models()` returns `list[ai.ModelInfo]` (`id`, `name`, `input_tokens`,
  `output_tokens`, `raw`).
- `await provider.send(ai.Request("POST", "/v1/messages/batches", {...}))` calls any route
  with key, retries and middleware; returns Stario's `Response` (400+ raises `APIError`).
- `provider.batches`, `provider.client` (Stario `Client`), `provider.name`.

## Model

- `model.name`, `model.provider`, `model.defaults`.
- `model.with_options(**options)` returns the model with new defaults (does not own provider).
- A prompt is a `str` (one user message), `ai.Message`, or list of messages.

All calls are async:

- `generate(prompt, *, output=None, **options)` -> `Reply` (`.output` for `output=T`);
  `prompt` may be a `Request`.
- `stream(prompt, *, output=None, **options)` -> `Stream` (`async with`); takes a `Request`.
- `extract(T, prompt, *, retries=0, **options)` -> `T`. `retries=1` sends back the parse
  error once. Raises `RefusalError`, `IncompleteError`, or `OutputError` (including on tool
  calls: use `run(..., output=T)`).
- `run(prompt, *, tools=None, max_steps=10, output=None, on_step=None, concurrency=None,
  on_tool_error=None, **options)` -> `Run`. `on_step(reply)` runs before tools (sync/async).
  A forcing `tool_choice` applies to step 1 only. After `max_steps`, `run.stop == "tool_calls"`.
- `request(prompt, *, output=None, stream=False, **options)` -> copied `ai.Request`:
  `method`, `path`, `body`, `headers`, `stream`, `output`, `form`, `files`, `binary`, `timeout`.
- `count_tokens(prompt, **options)` -> `TokenCount` (`tokens`; `int(count)`).
- `embed(texts, *, dimensions=None, extra=None, headers=None, timeout=..., batch_size=None,
  concurrency=4)` -> `Embeddings`.
- `image(prompt, *, images=(), mask=None, size=None, aspect_ratio=None, quality=None,
  n=None, background=None, format=None, extra=None, headers=None, timeout=...)` -> `Images`.
- `transcribe(audio, *, language=None, prompt=None, detailed=False, extra=None,
  headers=None, timeout=...)` -> `Transcript`.
- `speak(text, *, voice, format=None, instructions=None, speed=None, extra=None,
  headers=None, timeout=...)` -> `Audio`.
- `batch({key: prompt}, *, output=None, **options)` -> `Batch` (`references/jobs.md`).

## Options

A model keeps default options; a call's options replace them, but `extra` and `headers`
merge. `None` means unset. An unknown name raises `TypeError` with the closest name.

- `system`: the system prompt.
- `max_tokens`: the output limit (Anthropic needs one: 16 000 when unset).
- `temperature`, `stop_sequences`: sent where the vendor has the field.
- `effort`: `"low"` ... `"max"`, sent as given; `thinking=True`: readable reasoning summaries.
- `tools`, `tool_choice`: `"auto"`, `"none"`, `"required"`, a tool name, or a vendor dict.
  Checked against `tools` (use `"required"`, not `"any"`).
- `cache=True`: prompt caching where opt-in (Anthropic); automatic elsewhere.
- `extra`: deep-merged into the body last (edit `model.request()` to replace tagged dicts
  like `response_format` or `thinkingConfig`); `headers`; `timeout` (`None`: no limit).
- `ai.schema_of(T, strict=True)` returns the JSON Schema for a type.
- `APIError` carries `status`, `kind`, `model`, `method`, `path`, `request_id`,
  `retry_after`, `headers`, `body`.

## Results

- `Reply[T]` (`output=T`): `text`, `thinking`, `tool_calls`, `images`, `message` (append it to go on),
  `stop`, `stop_raw` (the vendor's word), `usage`, `model`, `id`, `output`, `raw` (the
  vendor's JSON), `headers` (`reply.headers.get("request-id")`), `status`.
- `stop`: `"end"`, `"max_tokens"`, `"tool_calls"`, `"stop_sequence"`, `"refusal"`,
  `"content_filter"`, `"pause"` (a server tool paused: send the turn back), `"cancelled"`
  (a stream left early), `"other"`.
- `Usage`: `input` (cached tokens included), `output`, `cache_read`, `cache_write`,
  `reasoning`, `total`, `raw`; `a + b` adds two.
- `Run[T]`: `replies`, `messages` (the whole conversation), `usage` (summed), `reply`, `text`,
  `output`, `stop`, `steps`.
- `Stream`: `s.text()` yields text; `async for event in s` yields `ai.TextDelta(text)`,
  `ai.ThinkingDelta(text)`, `ai.ToolCallDelta(index, id, name, arguments)` and
  `ai.VendorEvent(type, data)`; `await s.final()` reads the rest; `s.reply` after the end
  (before it raises `AIWireError`); `s.response` (status, headers) once open.
- A stream cut before the vendor's last event raises `ai.StreamEndedError` (`.reply`).
- `Embeddings`: `vectors` (one `array("f")` per text, in order), `usage`, `model`, `raw`;
  `len(e)`, `e[i]`.
- `Images`: `images` (`list[ai.Image]`), `image` (the first), `text`, `usage`, `model`, `raw`.
- `Transcript`: `text`, `language`, `duration`, `segments`, `usage`, `raw`.
