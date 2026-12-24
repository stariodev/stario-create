# Vendors

Checked against stario-aiwire 0.4.0. Each function returns an `ai.Provider` and takes the
provider settings. With no key passed, it reads the env var named here; with none, it
raises `AIWireError` naming the var and the vendor's key page.

## Direct vendors

- `ai.anthropic(api_key=None, *, base_url=None, betas=(), anthropic_version="2026-10-21")`:
  `ANTHROPIC_API_KEY`, or `ANTHROPIC_AUTH_TOKEN` (a bearer token); `ANTHROPIC_BASE_URL`.
  `betas` go in `anthropic-beta`. `anthropic_version=` targets another Messages version
  (also on `ai.azure_anthropic`).
- `ai.openai(api_key=None, *, base_url=None, api="responses", organization=None,
  project=None)`: `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID`.
  `api="chat"` speaks Chat Completions instead of Responses.
- `ai.gemini(api_key=None, *, base_url=None)`: `GEMINI_API_KEY` or `GOOGLE_API_KEY`.
- Chat Completions hosts, each `(api_key=None, *, base_url=None)`: `ai.openrouter`,
  `ai.groq`, `ai.deepseek`, `ai.xai`, `ai.mistral`, `ai.together`, `ai.fireworks`,
  `ai.cerebras`; the key is `<NAME>_API_KEY` (`GROQ_API_KEY`).
- `ai.ollama(base_url=None)`: `OLLAMA_HOST`, else `http://localhost:11434`; no key.
- `ai.compatible(base_url, api_key=None, *, name="compatible", max_tokens_field="max_tokens",
  system_role="system", stream_usage=True)`: vLLM, LM Studio, a gateway.
- `ai.connect("vendor:model", *, settings=None, **options)`: a `Model` that owns its
  provider (`async with`), for scripts. Vendors: the names above, `azure`,
  `azure-anthropic`, `bedrock`, `vertex`, `vertex-anthropic`, `databricks`.
  `settings={...}` holds the provider function's keywords (`{"region": "eu-west-1"}`).

## What each wire offers

A call or a setting the vendor does not offer raises `UnsupportedError` before a request.

- Every wire: chat, streams, tools, typed output, images and PDFs in, `models()`.
- Anthropic: `count_tokens`, batches. No `embed`, `image`, `speak`, `transcribe`, audio
  in, or `temperature`.
- OpenAI Responses: `count_tokens`, batches, `embed`, `image`, `speak`, `transcribe`. No
  `stop_sequences`, no audio in: `api="chat"` has both, but no `count_tokens`.
- Gemini: `count_tokens`, batches, audio in, `embed`, `image` (no `quality`, `format`,
  `mask`, `n`), `speak` (raw PCM, `audio.to_wav()`; no `instructions`, `speed`, `format`).
  No `transcribe`: send the audio and ask for the text.
- Chat hosts: `embed`, `image`, `speak`, `transcribe` through OpenAI's routes where the
  host has them (a 404 otherwise); no `count_tokens`.
- `effort` goes to Anthropic `output_config.effort`, OpenAI `reasoning.effort`, Chat
  `reasoning_effort`, Gemini `thinkingLevel` (upper case; `"max"` raises).
- `thinking=True`: Anthropic adaptive thinking with summaries, OpenAI reasoning summaries,
  Gemini thought summaries; Chat Completions raises.
- `cache=True` matters on Anthropic only; the others cache by themselves.

## When a missing key raises

- `anthropic`, `openai`, `gemini`, the Chat hosts and `databricks`: when the provider is
  made (in bootstrap), naming the env var.
- `azure`, `azure_anthropic`, `bedrock`, `vertex`: a missing endpoint, resource, region or
  project raises when made; missing credentials raise at the first call.
- Tests never reach either: `vendor.like` replaces the provider function
  (`references/testing.md`). Cloud hosts and their credentials: `references/clouds.md`.
