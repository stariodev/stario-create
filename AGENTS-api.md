<!-- BEGIN stario-create -->
# Stario API guide

How to build a Stario JSON API. This is the default; when the developer asks for something else, do that. App notes live in `## This app` at the end.

Stario is a Python HTTP framework. This app has no HTML and no Datastar. A handler reads the request and writes JSON or text. Docs: https://stario.dev/docs.

Before you call work done, run `just check` (ruff, ruff format, pyrefly, pytest) and fix every failure.

## Stario rules

- Not ASGI: no Uvicorn, FastAPI, or response objects. The main module runs `asyncio.run(serve(bootstrap))`.
- `bootstrap(app: App, span: Span)` is an async generator with one `yield`: build shared objects, register routes, `yield`, clean up. Routes are fixed after `bootstrap`.
- A handler is `async def handler(c: Context, w: Writer) -> None`. It answers once: `w.json`, `w.text`, `w.empty`, or `w.redirect` (303 default).
- `Route("GET /apps/{name}")` is one method on one path; a GET route answers HEAD too. `app.add(ROUTE, handler)` registers it; `ROUTE.href(name)` builds the path. No `url_for`, no `app.get`.
- A literal segment beats a parameter, in any order: `/rooms/live` and `/rooms/{room_id}` both work.
- `c.match.params`, `c.req.query`, `c.req.cookies`, `c.req.peer` (direct TCP peer IP, `""` on Unix sockets or in-memory). Middleware shares typed per-request state through `StateKey[T]` (`USER: StateKey[User] = StateKey("user")`; `c.set`, `c.get`, `c.require`, `c.delete`). Middleware is `(inner: Handler) -> Handler`: `app.use(*mw)` applies globally, `with app.group(*mw):` wraps explicit route and `not_found`/`method_not_allowed` blocks, and `app.routes()` / `app.middleware` inspect registrations.
- A long loop iterates `c.alive(source)`. Background work is `c.app.create_task(coro)`, never bare `asyncio.create_task`. A timer loop reads `shutdown = app.shutdown` once, then ends each pass with `await asyncio.wait({shutdown}, timeout=interval)`, never `asyncio.sleep`, so it stops at once on shutdown. A write to a client that left does nothing and never raises: a loop of your own checks `c.disconnected` (or `w.disconnected`).
- JSON goes through `stario.json` (`w.json`, `await read_json(c.req, Schema)`), not `json.dumps`. Default `loads()` follows strict RFC 8259 (`NaN`/`Infinity` raise `ValueError`).
- One process, one event loop. Shared state is an object built in `bootstrap` and passed to the code that registers routes. No module-level state. No `os.environ` outside the config module.
- Stario does not read `.env`. Settings come from the environment; `set dotenv-load := true` in the `justfile` loads a local `.env`.

## Requests

- `await read_json(c.req, Schema)` reads and validates top-level `TypedDict` keys (`Literal[...]`, finite `float`, `NotRequired`/`Required`), raising `RequestBodyError` (415/413/408/400). `await c.req.body()` and `c.req.stream()` accept 10 MiB (`STARIO_REQUESTS_MAX_BODY_BYTES`); pass `max_size=` to override.
- Validate every input. Malformed or forged input gets `w.text("why", status=400)` (or 404, 403, 409) and `return`.
- In a handler: read input, validate (4xx and `return`), do the work, reply.
- Slow work (a build, a download, a model call) runs in `c.app.create_task(self.run(job, c.span.step("job.run")))`. The handler records the job and replies. The task works inside `with span:`, updates the job status, and marks the job failed on `CancelledError` (Stario cancels it at shutdown). A client reads that status from another route.
- A delay, a timeout, or an external client is a config field, so tests run fast and use fakes.

## Storage

Choose with the developer. Do not add a database the app does not need.

- No persistence: an object built in `bootstrap`.
- SQLite: litewriter is the recommended default. Plain `sqlite3` is fine for a small app.
- Every statement in `schema` is `IF NOT EXISTS`.
- Files live in `config.data_dir`: `$PROJECT_DATA_DIR`, or `./data` on a laptop. Yard sets `/data`, which survives every deploy. The database is `config.db_path` there. Tests set `PROJECT_DATA_DIR` to `tmp_path`.

## Code shape

- Routes that share dependencies live in one class: a frozen dataclass whose fields are the dependencies, `register(app)` adds the routes, and each route is one method (`app.add(APP, self.show)`). No handler factories.
- Code that wraps one external tool (a CLI, a socket, an HTTP API) is an adapter. Tests replace it with a fake.
- An outside HTTP API: one `stario.Client(base_url=..., timeout=10)` opened in `bootstrap` (`async with`) and passed to its adapter; no httpx. A test builds the client with `transport=AppTransport(fake)` (`stario.http.client`), where `fake` is a Stario `App` that answers as the service does.
- Queries and service methods are named by verb: `list_*`, `get_*` (one or `None`), `add_*`, `set_*`, `remove_*`.
- Fewer, fuller functions. Inline a function with one call site. No compatibility aliases, no comments that repeat the code.

## Tests

Tests run the production `bootstrap` through `TestClient` (pass `peer="203.0.113.10"` when testing `c.req.peer`). Each route: a good request returns the expected status and body; malformed input returns 400. A service test builds the service with fake adapters. That is the proof. Do not open a browser.

## Cursor Cloud specific instructions

Install is `.cursor/cloud-install.sh`. Prove a change with `TestClient`. Do not use computer use.

<!-- END stario-create -->

## This app

Notes for this app go below. `stario-create sync` replaces the text above and keeps this section.
