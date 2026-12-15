# Request paths and bodies per wire

What `vendor.last` shows in a test, checked by running each fake (stario-aiwire 0.3.0).
Paths are the fake's; a real host adds its own prefix (Databricks `/serving-endpoints`).
`r = vendor.last`: `r.path`, `r.method`, `r.headers`, and `r["key"]` reads the JSON body.

## `"anthropic"` (Anthropic, Bedrock, Vertex Claude, Foundry)

- Chat and stream: `POST /v1/messages` (a stream sets `r["stream"]`).
- System prompt: `r["system"]`. The user's text: `r["messages"][-1]["content"]` (a str for
  one text, else a list of blocks).
- A tool result: `r["messages"][-1]["content"][0]` is `{"type": "tool_result",
  "tool_use_id": ..., "content": "..."}` (`"is_error": True` when the tool raised).
- No embed, image, speech or transcription route.

## `"openai"` (Responses: OpenAI, Azure)

- Chat and stream: `POST /v1/responses`.
- System prompt: `r["instructions"]`. The user's text: `r["input"][-1]["content"]`.
- A tool result: `r["input"][-1]` is `{"type": "function_call_output", "call_id": ...,
  "output": "..."}`.
- Embed: `POST /v1/embeddings`, the texts in `r["input"]`.
- Image: `POST /v1/images/generations` (`r["prompt"]`); with `images=`, `/v1/images/edits`.
- Speech: `POST /v1/audio/speech`, the text in `r["input"]`, `r["voice"]`.
- Transcription: `POST /v1/audio/transcriptions`, a multipart form (`r.body` is bytes).

## `"chat"` (Chat Completions: OpenAI `api="chat"`, Groq, Databricks...)

- Chat and stream: `POST /v1/chat/completions`.
- System prompt: `r["messages"][0]` (`"role": "system"`). The
  user's text: `r["messages"][-1]["content"]`.
- A tool result: `r["messages"][-1]` is `{"role": "tool", "tool_call_id": ...,
  "content": "..."}`.
- Embed, image, edit, speech and transcription: the same paths and fields as `"openai"`.

## `"gemini"` (Gemini, Vertex Gemini)

- Chat: `POST /v1beta/models/<model>:generateContent`; stream:
  `/v1beta/models/<model>:streamGenerateContent` (`r.query == "alt=sse"`).
- System prompt: `r["systemInstruction"]["parts"][0]["text"]`. The user's text:
  `r["contents"][-1]["parts"][0]["text"]`.
- A tool result: `r["contents"][-1]["parts"][0]["functionResponse"]` is `{"id": ...,
  "name": ..., "response": {"result": "..."}}` (`"error"` when the tool raised).
- Embed: `POST /v1beta/models/<model>:batchEmbedContents`, the text of item `i` in
  `r["requests"][i]["content"]["parts"][0]["text"]`.
- Image and speech: the chat route; `r["generationConfig"]["responseModalities"]` is
  `["TEXT", "IMAGE"]` or `["AUDIO"]`, the prompt in `r["contents"]`.
- No transcription route.

```python
# tests/test_wire.py
async def test_the_question_reaches_the_model(client, vendor):
    vendor.add("Fine.")
    await client.post("/chat", json={"question": "How are you?"})
    r = vendor.last
    assert (r.method, r.path) == ("POST", "/v1/messages")
    assert r["messages"][-1]["content"] == "How are you?"
    assert r["system"] == "Answer from the saved bookmarks. Use the tools."
```
