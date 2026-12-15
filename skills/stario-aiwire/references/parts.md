# Messages, files, tools, typed output, errors

One fact per line, checked against stario-aiwire 0.3.0.

## Messages and parts

- `ai.user(*parts)`, `ai.assistant(*parts)`, `ai.system(text)` return an `ai.Message`
  (`role`, `parts`); `message.text`, `message.tool_calls`, `message.images`.
- A conversation is a list: `[ai.user("Hi"), reply.message, ai.user("And then?")]`.
  `ai.dumps(messages)`, `ai.loads(text)` save and read it whole (`references/history.md`).
- Leading system messages join `system=` (blank line between). A later one goes where the
  vendor takes it; Gemini and Databricks raise `UnsupportedError`.
- A part is a `str`, `ai.Text`, `ai.Image`, `ai.Audio`, `ai.Document`, `ai.ToolCall`,
  `ai.ToolResult`, `ai.Thinking` or `ai.VendorBlock`.
- `ai.Text(text, cache=True)` marks a prompt-cache breakpoint after it (Anthropic
  `cache_control`); other vendors get the text.
- `ai.Image(data, "image/jpeg")`, `ai.Image.file(path)` (the type from the extension),
  `ai.Image.from_url(url)` (the vendor fetches it).
- `ai.Audio(data, media_type, name=None)`, `ai.Audio.file(path)`; `audio.format` (`"mp3"`,
  `"wav"`...); `audio.to_wav()` wraps raw PCM in a WAV header.
- `ai.Document(data, "application/pdf", name=None)`, `ai.Document.file(path)`: PDF or text.
- Image, Audio, Document: `.data` (bytes), `.media_type`, `.base64()`, `.data_url()`,
  `.save(path)`. Raw bytes need a media type: no type is guessed.
- A part a vendor made keeps `vendor` and `raw` and goes back to that vendor unchanged
  (thinking signatures, server tool blocks); another vendor gets the words.
- `ai.ToolCall(id, name, arguments, invalid=None)`; `ai.ToolResult(id, content,
  is_error=False, name=None)`; `ai.Thinking(text)`; `ai.VendorBlock(vendor, raw)` for any
  block the library does not model (`block.type`).

## Tools

- `ai.tool(fn)`, `@ai.tool`, or `@ai.tool(name=None, description=None, strict=False)`
  returns an `ai.Tool` (`name`, `description`, `parameters`, `fn`, `strict`).
- The name is the function's; the description is the docstring's first paragraph; a
  parameter's description is its `Args:` line or `Annotated[str, "..."]`.
- Each parameter needs a type hint; `*args` and `**kwargs` raise `TypeError`. A parameter
  with a default is optional; `strict=True` makes every one required.
- Types: `str`, `int`, `float`, `bool`, `None`, `Literal`, `Enum`, lists, tuples, sets,
  unions, `datetime.date`, `datetime.datetime`, dataclasses, TypedDicts, NamedTuples. The
  arguments arrive as those types.
- A tool may be sync or async, a bound method too. A sync tool runs on the event loop: a
  tool that waits on I/O is `async def`.
- A tool returns a `str`, an `Image`, a list of them, or any JSON value (sent as JSON).
- A raise becomes an error result the model reads: `"ValueError: <message>"`, or the text
  `on_tool_error(call, exc)` returns (keep internal details from the model with it).
- An unknown tool name or arguments that are not valid JSON become error results too.
- `await ai.call_tools(calls, tools, *, concurrency=None, on_error=None)` runs the calls
  at once and returns one user `Message` with every `ToolResult`, in call order.
- A dict in `tools=` is the vendor's own tool, sent as is (Anthropic
  `{"type": "web_search_20260209", "name": "web_search"}`); a dict for another wire raises
  `UnsupportedError`.

## Typed output

- `output=` and `extract` take a dataclass, TypedDict, NamedTuple, `Literal`, `Enum`,
  union, list, `Annotated[T, "description"]`, a JSON Schema dict (the output is then the
  parsed JSON), or a pydantic model (pydantic is not a dependency).
- The schema is strict: every field is required; `T | None` is the way to an empty field.
- A `Literal` of any JSON scalars works: `Literal[1, 2, 3]` is an integer enum, and the
  answer must be one of them with that type (`2`, not `"2"`).
- `reply.stop` of `"refusal"` or `"content_filter"` raises `RefusalError`; `"max_tokens"`
  raises `IncompleteError`; JSON that does not fit raises `OutputError`. Each has `.reply`.

```python
from typing import Literal

import stario_aiwire as ai


@dataclass(frozen=True, slots=True)
class Receipt:
    """A shop receipt."""  # the docstring becomes the schema's description

    shop: str
    total: float
    kind: Literal["food", "other"]


async def read_receipt(model: ai.Model, photo: bytes) -> Receipt | None:
    """None when the model refuses, stops early, or answers JSON that does not fit."""
    prompt = ai.user("Read this receipt.", ai.Image(photo, "image/jpeg"))
    try:
        return await model.extract(Receipt, prompt, retries=1)
    except ai.OutputError:  # RefusalError and IncompleteError too; `.reply` holds the answer
        return None
```

## Errors

- `ai.AIWireError`: the base of every error the library raises.
- `ai.APIError`: the vendor answered with an error. `status` (`None` for an error inside a
  stream), `kind` (`"rate_limit_error"`, `"RESOURCE_EXHAUSTED"`), `message`, `request_id`,
  `retry_after`, `headers`, `body`, `vendor`.
- Its subclasses by status: `ai.BadRequestError` (400, 404, 413, 422; a wrong model name
  too), `ai.AuthenticationError` (401, 403), `ai.RateLimitError` (429, a spend cap too),
  `ai.OverloadedError` (503, 529), `ai.ServerError` (any other 5xx).
- `ai.UnsupportedError` (also a `ValueError`): the vendor has no field or route for what
  the call asks; raised before the request.
- `ai.OutputError`, `ai.RefusalError`, `ai.IncompleteError`: typed output failed; `.reply`.
- `ai.StreamEndedError`: a stream closed before the vendor's last event; `.reply`.
- Not `AIWireError`: a failed connect, a broken connection and a deadline come from
  Stario's client, `stario.http.client.ConnectError` and `ProtocolError` (both
  `ClientError`), and the builtin `TimeoutError`.
- A notice per error in a Datastar command: catch `ai.RateLimitError` before
  `(ai.AIWireError, ClientError, TimeoutError)`.
