# Usage, costs, limits, fallback

Checked against stario-aiwire 0.3.0.

## Usage

- `on_usage=` on a provider takes `def hook(model: str, usage: ai.Usage) -> None` (or an
  `async def`). It runs after every call that reports usage: replies, streams (a
  cancelled one too), each `extract` retry, embeddings, images, transcripts. Speech
  reports no usage; batch results do not reach it (read `result.reply.usage`).
- `model` is the name the vendor reported (`reply.model`), else the model's own name.
- `ai.Usage`: `input` (cached tokens included), `output`, `cache_read`, `cache_write`,
  `reasoning`, `total`, `raw`.

## Prices

- `from stario_aiwire import prices`: `prices.cost(reply)` or `prices.cost(model, usage, *,
  batch=False)` returns a `prices.Cost` (`.total` a `Decimal` in US dollars; `float(c)`), or
  `None` for a model with no price: never zero. Price each call alone (tiers depend on its
  prompt), not the summed usage of a `run`.
- Built-in list prices on `prices.AS_OF` (10 December 2026): the chat models of Anthropic
  (Claude 4.5 and later), OpenAI (GPT-4o and later, o3) and its `text-embedding-3-*`
  models, Gemini, xAI Grok and DeepSeek. No image or speech model, no Gemini embedding
  model, no fine-tune or deployment name.
- `prices.lookup(name)` strips host prefixes and versions: `global.anthropic.claude-opus-5-5`
  and `us.anthropic.claude-opus-5-5-v1:0` (Bedrock), `claude-opus-5-5@20261001` (Vertex),
  `models/gemini-4-neon`, `openai/gpt-6.2-sol` all find their model. A Bedrock ARN and the
  Databricks names (`databricks-claude-sonnet-5`, `system.ai.claude-opus-5-5`) do not: add
  them.
- `prices.add("databricks-claude-sonnet-5", like="claude-sonnet-5")` copies a price;
  `prices.add("my-model", input=1, output=4)` sets one (dollars per million tokens).

## A spend cap

- `prices.Tally(limit=None, unpriced=None)` adds up costs; pass it as `on_usage=`.
  `tally.total`, `tally.left` (`None` with no limit), `tally.by_model`, `tally.unpriced`
  (model to `Usage`), `tally.calls`, `tally.blocked`.
- `tally.guard()` is a middleware: once `total` reaches `limit` (dollars), each new request
  on that provider raises `prices.BudgetError` (an `AIWireError`). Calls in flight still
  finish and count. `tally.blocked` is True when the guard would refuse: a page asks it
  first and shows a notice instead of a button.
- Unpriced usage goes to `tally.unpriced` and never counts toward `limit`. With a `limit`,
  the default `unpriced="block"` makes the guard refuse the next call after usage of a model
  with no price (`BudgetError` naming it); `"allow"` only counts it. The table has no image,
  speech or transcription model, and not every chat model: check `prices.lookup(name)` and
  `prices.add(...)` each missing one at a price the app picks. Speech reports no usage.
- A cap per user: add `prices.cost(reply)` to that user's row; check it before each call.
- The provider rule holds: give `on_usage=` and `middleware=` to the app's `provider()` at
  the call site, so `vendor.like` keeps them and the cap works in tests (`wire="openai"`).

```python
from stario_aiwire import prices

prices.add("gpt-image-2", input="5", output="40")  # the app's price: the table has none
tally = prices.Tally(limit="5.00")  # dollars, for this process; unpriced models block
async with provider(config.openai_api_key, on_usage=tally, middleware=[tally.guard()]) as oa:
    ...  # pass `tally` to the page class too, for `tally.blocked`
```

## Rate limits and retries

- `max_retries=2`: retries before the first answer byte, on a failed connect and on 408,
  409, 429, 5xx and 529, after the vendor's `retry-after` (a wait over 60 s raises). With no
  header: 0.5 s, doubling, at most 8 s.
- `max_concurrency=4`: calls in flight on the provider; a stream holds its place until its
  block ends. `tokens_per_minute=200_000`: a new call waits while the tokens reported in the
  last 60 s reach it. `attempt_middleware=[ai.throttle(60, per=60)]` spaces requests.

## Fallback

- `ai.fallback(*models, when=worth_another, on_fallback=None) -> ai.Fallback`. Type the
  field that holds one `ai.Fallback` (or `ai.Model | ai.Fallback` when either fits).
- `Fallback` has `generate`, `extract`, `stream` (`async with`: the first model's stream
  that opens; it falls back only while it opens), `run` (each tool step falls back on its
  own) and `aclose`, with the same options as a model (`tools=`, `system=`...). It takes a
  prompt, never a `Request`; no models raises `ValueError`.
- The next model gets the call after a `ConnectError`, a `TimeoutError`, or an `APIError`
  with status 408, 409, 429, 500, 502, 503, 504, 529 or none. A bad request, a refusal or
  an `OutputError` raises at once; the last model's error raises as it is.
- Each provider's own retries run first: a model is left only after its provider gave up.
- `on_fallback(model, exc)` (sync or async) hears each model that was left.

```python
import stario_aiwire as ai

async with ai.bedrock("eu-central-1") as aws, ai.vertex("my-project", "europe-west4") as gcp:
    answerer: ai.Fallback = ai.fallback(
        aws.model("global.anthropic.claude-opus-5-5"), gcp.model("gemini-4-neon")
    )
```
