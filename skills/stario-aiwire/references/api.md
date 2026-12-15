# Providers, models, calls, results

Checked against stario-aiwire 0.3.0. `import stario_aiwire as ai`.

## Provider

- `ai.Provider`: the connection to one vendor (a Stario `Client`, HTTP/2). Open it with
  `async with` in bootstrap.
- `provider.model(name, **options)` returns an `ai.Model`: a name and default options. A
  model is a cheap value; all models of one provider share its connection.
- Settings every provider function takes: `headers=`, `params=` (sent on every request),
  `middleware=` (Stario client middleware, once per call), `attempt_middleware=` (once per
  attempt, inside the retries), `timeout=600` (seconds per call), `stream_timeout=None`,
  `stall_timeout=None` (longest gap between bytes), `max_retries=2`,
  `max_response_bytes=64 MiB`, `transport=`, `shared=None` (several event loops),
  `on_usage=` (`(model: str, usage: ai.Usage)`, sync or async), `max_concurrency=None`,
  `tokens_per_minute=None`, `tracer=None`.
- `await provider.models()` returns `list[ai.ModelInfo]` (`id`, `name`, `input_tokens`,
  `output_tokens`, `raw`).
- `await provider.send(ai.Request("POST", "/v1/messages/batches", {...}))` reaches any route
  with the provider's key, retries and middleware; it returns Stario's `Response`, and a
  status of 400 or more raises the vendor's `APIError`.
- `provider.batches` (batch jobs), `provider.client` (the Stario `Client`), `provider.name`.

## Model

- `model.name`, `model.provider`, `model.defaults`.
- `model.with_options(**options)` returns the same model with other defaults.
- A prompt is a `str` (one user message), an `ai.Message`, or a list of messages.

Every call is async:

- `generate(prompt, *, output=None, **options)` returns a `Reply`. With `output=T`,
  `reply.output` is a `T`. `prompt` may also be a `Request`.
- `stream(prompt, *, output=None, **options)` returns a `Stream`: `async with`.
- `extract(T, prompt, *, retries=0, **options)` returns a `T`. `retries=1` shows the model
  its answer and the parse error once. It raises `RefusalError`, `IncompleteError` or
  `OutputError`. Tool calls as the answer raise `OutputError`: use `run(..., output=T)`.
- `run(prompt, *, tools=None, max_steps=10, output=None, on_step=None, concurrency=None,
  on_tool_error=None, **options)` returns a `Run`. `tools=None` takes the model's default
  `tools`. `on_step(reply)` sees each reply before its tools run (sync or async). A forcing
  `tool_choice` applies to the first step only. After `max_steps`, `run.stop` is
  `"tool_calls"`.
- `request(prompt, *, output=None, stream=False, **options)` returns the `ai.Request` a call
  would send (a copy): `method`, `path`, `body` (a dict), `headers`, `stream`, `output`,
  `form`, `files`, `binary`, `timeout`. Change `req.body`, then `await model.generate(req)`
  (`model.stream(req)` for one built with `stream=True`); it takes no more options.
- `count_tokens(prompt, **options)` returns a `TokenCount` (`tokens`; `int(count)`).
- `embed(texts, *, dimensions=None, extra=None, headers=None, timeout=..., batch_size=None,
  concurrency=4)` returns `Embeddings`. `texts` is a list.
  `batch_size=100` sends 100 texts per request, `concurrency` requests at once.
- `image(prompt, *, images=(), mask=None, size=None, aspect_ratio=None, quality=None,
  n=None, background=None, format=None, extra=None, headers=None, timeout=...)` returns
  `Images`. `images=[img]` edits those images.
- `transcribe(audio, *, language=None, prompt=None, detailed=False, extra=None,
  headers=None, timeout=...)` returns a `Transcript`. `detailed=True` asks for segments.
- `speak(text, *, voice, format=None, instructions=None, speed=None, extra=None,
  headers=None, timeout=...)` returns an `Audio` as the vendor sent it.
- `batch({key: prompt}, *, output=None, **options)` returns a `Batch` (`references/jobs.md`).

## Options

A model keeps default options; a call's options replace them, but `extra` and `headers`
merge. `None` means unset. An unknown name raises `TypeError` with the closest name.

- `system`: the system prompt.
- `max_tokens`: the output limit (Anthropic needs one: 16 000 when unset).
- `temperature`, `stop_sequences`: sent where the vendor has the field.
- `effort`: `"low"` ... `"max"`, sent as given; `thinking=True`: readable reasoning summaries.
- `tools`, `tool_choice`: `"auto"`, `"none"`, `"required"`, a tool name, or a vendor dict.
- `cache=True`: prompt caching where it is opt-in (Anthropic); automatic elsewhere.
- `extra`: merged into the body last (nested dicts merge); `headers`; `timeout` (seconds;
  `None` is no limit).

## Results

- `Reply`: `text`, `thinking`, `tool_calls`, `images`, `message` (append it to go on),
  `stop`, `stop_raw` (the vendor's word), `usage`, `model`, `id`, `output`, `raw` (the
  vendor's JSON), `headers` (`reply.headers.get("request-id")`), `status`.
- `stop`: `"end"`, `"max_tokens"`, `"tool_calls"`, `"stop_sequence"`, `"refusal"`,
  `"content_filter"`, `"pause"` (a server tool paused: send the turn back), `"cancelled"`
  (a stream left early), `"other"`.
- `Usage`: `input` (cached tokens included), `output`, `cache_read`, `cache_write`,
  `reasoning`, `total`, `raw`; `a + b` adds two.
- `Run`: `replies`, `messages` (the whole conversation), `usage` (summed), `reply`, `text`,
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
