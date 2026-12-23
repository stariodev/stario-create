---
name: stario-reference
description: Stario, Datastar and litewriter names past AGENTS.md - more data.* and at.* options, SSE morph modes, dialogs, infinite scroll, a live navbar count, uploads, signed cookies, middleware, error pages, server settings, JSON endpoints. Use when AGENTS.md lacks a name or pyrefly rejects one.
---

# Reference

One fact per line, checked against stario 6.0 and litewriter 0.4; AGENTS.md has the common
names. Imports: `from stario import App, Context, Files, Relay, Route, StateKey, Writer, classes, h, read_json`,
`from stario.datastar import SSE, at, data, literal, read_signals`,
`from stario.markup import HtmlElement, SafeString, baked`.

## Markup

- `h.HtmlDocument(...)` writes `<!doctype html>`; `h.Html` does not. Void tags (`h.Input`,
  `h.Img`, `h.Br`, `h.Meta`) take attributes only.
- Attribute values: `str`, `int`, `float`, `True` (bare attribute), `False`/`None` (left out).
  `{"class": "a b"}` or `classes("a", {"b": cond})`.
- Children: `str` (escaped), numbers, elements, `None` (nothing), lists, `SafeString`. A `bool`
  child raises: write `"yes" if x else "no"`.
- `SafeString(html)` sends raw HTML: never user text. Render user Markdown with HTML off
  (`MarkdownIt("commonmark", {"html": False}).render(text)` from `markdown-it-py`) before wrapping.
- `@baked` returns a `SafeString`. Every parameter must appear as a child or a whole attribute
  value; no `if`, `==`, f-string or loop on one. Defaults are allowed.
- An SVG icon: `from stario.markup import svg`, `svg.Svg({"viewBox": "0 0 24 24"}, svg.Path({"d": d}))`.

## Datastar attributes (`data.*`)

- `data.signals({...}, if_missing=True)` keeps values a stream already set. Nested:
  `{"form.title": ""}` is `$form.title`.
- `data.computed("total", "$a + $b")`, `data.effect("expr")` (runs when its signals change),
  `data.ref("box")` (`$box` is the element).
- `data.on(event, expr, ..., prevent=True, stop=True, once=True, debounce="300ms",
  throttle="1s", delay="200ms", window=True | document=True | outside=True)`. Keys:
  `data.on("keydown", "evt.key === 'Escape' && ($open = false)", window=True)`.
- `data.on_intersect(expr, once=True, threshold=0.5)`, `data.on_interval(expr, duration="5s")`,
  `data.on_signal_patch(expr)`.
- `data.bind("x")` on an input, select, textarea, checkbox (a boolean), radio group (shared
  name); `data.bind("files")` on a file input gives a list of `FileSignal` (base64).
- `data.class_("active", expr)`, `data.classes({"a": expr})`, `data.attr("href", expr)`,
  `data.attrs({...})`, `data.style("width", "$pct + '%'")`, `data.text`, `data.show`.
- `data.indicator("saving")`: `$saving` is true while the element's request runs; put it on the
  element whose `data.on` sends it (a form, not its button).
- `data.ignore_morph()`: a repaint leaves this element alone. `data.preserve_attr("open")`:
  a repaint keeps that attribute (every `h.Dialog` needs it; the page check says so).
- Datastar Pro only (`stario.datastar.pro`, not in bundled JS): `persist`, `query_string`,
  `replace_url`, `scroll_into_view`, `animate`, `custom_validity`, `on_resize`, `on_raf`,
  `match_media`, `view_transition`, `clipboard`, `fit`, `intl`.

## Actions (`at.*`)

- `at.get/post/put/patch/delete(url, **options)` send every signal not starting with `_` (JSON
  body, or `?datastar=` on GET and DELETE). Options: `include="title|url"` or `exclude=...`
  (regex on names), `content_type="form"` with `selector="#f"` (send a form as a form),
  `headers={...}`, `payload="{id: $x}"` (JS expression) or `payload={"title": title}` (data
  literal; combining with `include`/`exclude` raises).
- Expressions: `@post('/x')` is what `at.post("/x")` returns. Several statements are several
  arguments: `data.on("click", "$busy = true", at.post(SAVE.href()))`.
- `literal(v)` (`stario.datastar`; `v` a `SignalValue`): a Python value as a JS literal.

## SSE answers (`SSE(w)`)

- `patch_elements(el, mode=...)`: `outer` (default, morph by id), `inner`, `replace`,
  `prepend`, `append`, `before`, `after`; `selector="#list"` targets another element.
  `el` may be a list of elements.
- `patch_signals({...})`, `remove("#id")`, `navigate(url)`, `replace_url(url)`,
  `execute_script(code)` (trusted code), `ping()`, `open()` (headers before the first event).
- One answer may hold several events: patch the list, then clear the form signals.

## Recipes

- Edit dialog that survives repaints: keep `h.Dialog({"id": "edit"}, data.preserve_attr("open"),
  data.attr("open", "$editing"), ...)` outside the repainted element; the typed text lives in
  signals, so a repaint does not lose it.
- Infinite scroll: the last item of the list is a sentinel
  `h.Li({"id": "more"}, data.on_intersect(at.get(MORE.href(query={"page": n + 1})), once=True))`;
  the handler answers `sse.patch_elements(items, mode="append", selector="#list")` and then
  `sse.patch_elements(...)` with the next sentinel, or `sse.remove("#more")` at the end.
- Live navbar badge on every page: `h.Span({"id": "badge"}, data.init(at.get(BADGE_LIVE.href())), str(n))`.
  Keep its stream outside `session.require`: signed out, patch empty and return; signed in, watch
  `SELECT count(*) FROM alerts WHERE user_id = :u AND seen = 0` and patch the span. Render it in
  the page handler too (`page()` takes the header). Pages keep their own stream: one element, one stream.
- A stream whose row was deleted meanwhile (its read returns None) returns: the tab keeps what
  it shows until the next load. A stream never navigates.

## Server

- `Route("GET //{sub}.example.com/")` routes by host. `Route("POST", BASE + "/send")` joins.
- Middleware: `app.use(*mw)` (global), `with app.group(*mw):` (routes and 404/405),
  `app.add(R, fn, middleware=[mw])`. `def mw(inner: Handler) -> Handler` returns `async def h(c, w)`.
  `app.routes()` / `app.middleware` inspect.
- State: `USER: StateKey[User] = StateKey("user")`; `c.set`/`get`/`require`/`delete`. `c.req.peer`
  is the TCP peer IP (`""` on Unix/in-memory). `c.app.create_task(coro)` is waited on at shutdown.
  `c.disconnected` / `w.disconnected`: the client left.
- HTTP client: `stario.Client` (skill `stario-outside-api`).
- Errors: `catch_errors(MyError, respond=fn)` (`stario.http`, `async def fn(c, w, exc: BaseException)`);
  `app.not_found("/", handler)` is the 404 page; uncaught exceptions answer 500 and land in the trace.
- Uploads: `with await read_form(c.req, max_size=10_000_000) as form:` then `f = form.file("photo")`;
  `f.filename`, `f.content_type`, `await f.read()`. Serve uploads with `Files(dir, "/uploads", untrusted=True)`.
- Signed cookie: `SignedCookie("prefs", keys=[config.secret])` (`stario.cookies`, 32+ bytes);
  `.set(w, {...})`, `.get(c.req)` (`SignedValue.data` or None), `.delete(w)`. `delete_cookie(w, name)`.
- JSON: `w.json({"items": [...]}, 201)`; `await read_json(c.req, Schema)` (415/413/408/400; checks
  `Literal`/finite floats; `loads()` rejects `NaN`/`Infinity`).
- `security_headers(hsts=31536000)` adds HSTS; `same_origin()` refuses cross-site posts (403).
- Env: `STARIO_THREADS`, `STARIO_REQUESTS_MAX_BODY_BYTES`, `STARIO_GRACEFUL_SHUTDOWN_TIMEOUT`,
  `STARIO_TRACER=json`; `*.from_env()` loads configs/tracer.

## litewriter

- `await db.aquery(...)` / `aone` / `avalue`: a read on a worker thread, for a heavy query.
- `with db.snapshot():` several reads that see one state (no `await` inside).
- `tx.executemany(sql, [{...}, ...])`; `db.push(fn, ...)` writes without waiting.
- JSON in a column: `TEXT CHECK (json_valid(data))`, read with `data->>'name'`; write
  `dumps(value)` from `stario.json`.
- `IN` a list: `WHERE id IN (SELECT value FROM json_each(:ids))` with `ids=dumps(ids)`.
- Dates: store ISO text (`datetime('now')`, or `datetime.now(UTC).isoformat()`); sort as text.
- A row in, a row out: `db.query(sql, Row)` builds `Row(*columns)` in SELECT order.
