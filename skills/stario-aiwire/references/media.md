# Images, speech, transcripts, uploads and vectors in a page

Checked against stario-aiwire 0.3.0. Which vendor has which call: `references/vendors.md`.

## The calls

- `images = await model.image(prompt, size="1024x1024")`: options `images=[img]` (edit
  those), `mask=`, `size=`, `aspect_ratio=`, `quality=`, `n=`, `background=`, `format=`.
  `images.images` is a `list[ai.Image]`, `images.image` the first; `.data` (bytes),
  `.media_type` (`"image/png"`...), `.save(path)`.
- `audio = await model.speak(text, voice="alloy", format="mp3")`: options `voice` (required),
  `format`, `instructions`, `speed`. It returns an `ai.Audio` as the vendor sent it: `.data`,
  `.media_type`, `.save(path)`; Gemini sends raw PCM, `audio.to_wav()` makes a WAV file.
- `transcript = await model.transcribe(ai.Audio(data, "audio/webm", "talk.webm"))`:
  options `language="pl"`, `prompt=`, `detailed=True` (`transcript.segments`).
  `transcript.text`, `.language`, `.duration`.
- An upload comes from Stario: `with await read_form(c.req, max_size=10_000_000) as
  form:` (`stario.forms`), `f = form.file("photo")`, `data = await f.read()`,
  `f.content_type`, `f.filename`.
- Upload bytes become parts: `ai.Image(data, "image/jpeg")`, `ai.Audio(data, media_type,
  name)`, `ai.Document(data, "application/pdf")`. Raw bytes need their media type.
- Save files under `config.data_dir` (it survives deploys), or keep `.data` in a `BLOB`.
  Serve them with `w.respond(data, media_type.encode())`.

```python
# app/urls.py (add)
PICTURE = Route("GET /pictures/{name}")
DRAW = Route("POST /pictures")
```

```python
# app/pages/pictures.py
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

import stario_aiwire as ai
from stario import App, Context, Writer, h
from stario.datastar import SSE, read_signals

from app.urls import DRAW, PICTURE


class Wish(TypedDict):
    prompt: str


@dataclass(frozen=True, slots=True)
class PicturesPage:
    model: ai.Model  # an image model, `openai.model("gpt-image-2")`
    folder: Path  # config.data_dir / "pictures", made in bootstrap

    def register(self, app: App) -> None:
        app.add(DRAW, self.draw)
        app.add(PICTURE, self.picture)

    async def draw(self, c: Context, w: Writer) -> None:
        prompt = (await read_signals(c.req, Wish))["prompt"].strip()
        try:
            images = await self.model.image(prompt, size="1024x1024", format="png")
        except ai.AIWireError:
            SSE(w).patch_signals({"_error": "No picture this time. Try again."})
            return
        name = f"{uuid.uuid4().hex}.png"
        images.image.save(self.folder / name)
        SSE(w).patch_elements(h.Img({"id": "picture", "src": PICTURE.href(name), "alt": prompt}))

    async def picture(self, c: Context, w: Writer) -> None:
        name = c.match.params["name"]
        path = self.folder / name
        if not name.removesuffix(".png").isalnum() or not path.is_file():
            w.text("not found", status=404)
            return
        w.respond(path.read_bytes(), b"image/png")
```

In tests the fake plays an `ai.Image` for `image()`, `bytes` for `speak()` and a `str` for
`transcribe()`, else a default (`references/testing.md`).

## Vectors in SQLite

- `vectors = await model.embed(texts)` (a list; `batch_size=100` for many): store
  `bytes(vectors[i])` in a `BLOB`; read it back with `array("f", blob)`.
- Rank by cosine similarity: normalise each vector once, then sum the products. A few
  thousand rows fit in memory. All rows must come from one embedding model.
- The fake gives each text one fixed vector, so equal texts have a similarity of 1.

A saved conversation (every part, not only the text) and a tool that waits for a yes:
`references/history.md`.
