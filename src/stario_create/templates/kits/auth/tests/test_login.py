import base64
import sqlite3
import time
from typing import Any

import pytest
from litewriter import LiteWriter
from stario import App, Context, Route, Writer, json
from stario.cookies import SignedCookie
from stario.testing import TestClient

from app.auth.data import get_user, schema
from app.auth.providers import Flow, Http, LoginFailed
from app.auth.providers.google import GOOGLE, Google
from app.auth.providers.oidc import OidcIssuer
from app.auth.session import Session, current_user, local_path
from app.main import bootstrap
from app.urls import LOGIN, LOGIN_CALLBACK, LOGIN_START, LOGOUT
from tests.conftest import FakeProviders, login, start


def signed_in(client) -> bool:
    """The session cookie is set: __Host-session, or session under APP_DEV=1."""
    return any(name.endswith("session") for name in client.cookies)


def counts(tmp_path) -> tuple[int, int]:
    with sqlite3.connect(tmp_path / "app.sqlite3") as db:
        users = db.execute("SELECT count(*) FROM users").fetchone()[0]
        return users, db.execute("SELECT count(*) FROM identities").fetchone()[0]


async def test_a_protected_page_sends_a_visitor_to_login_and_back(client):
    app = App()
    session = Session(SignedCookie("session", keys=["x" * 32], secure=False), LOGIN.href())
    app.use(session.attach)

    async def secret(c: Context, w: Writer) -> None:
        w.text(f"user {current_user(c)}")

    with app.group(session.require):
        app.add(Route("GET /app"), secret)

    async with TestClient(app) as protected:
        r = await protected.get("/app?tab=2", follow_redirects=False)
        assert r.status_code == 303
        assert r.headers.get("location") == f"{LOGIN.href()}?next=%2Fapp%3Ftab%3D2"
        r = await protected.get("/app", headers={"datastar-request": "true"})
        assert "window.location" in r.text
    r = await login(client, next_url="/app?tab=2")
    assert r.headers.get("location") == "/app?tab=2"
    r = await client.get(LOGIN.href(query={"next": "/app/x"}), follow_redirects=False)
    assert r.headers.get("location") == "/app/x"


async def test_the_start_sends_state_nonce_and_pkce(client):
    query = await start(client)
    assert query["scope"] == "openid email profile"
    assert query["code_challenge_method"] == "S256"
    assert query["redirect_uri"] == f"http://testserver{LOGIN_CALLBACK.href('google')}"
    assert query["state"] and query["nonce"]


async def test_the_callback_url_keeps_the_port(client):
    r = await client.post(
        LOGIN_START.href("google"),
        data={"next": "/"},
        headers={"host": "127.0.0.1:8000"},
        follow_redirects=False,
    )
    assert "redirect_uri=http%3A%2F%2F127.0.0.1%3A8000%2Flogin%2Fgoogle%2Fcallback" in str(
        r.headers.get("location")
    )


async def test_login_then_logout(client):
    assert (await login(client)).headers.get("location") == "/"
    assert signed_in(client)
    await client.post(LOGOUT.href(), follow_redirects=False)
    assert not signed_in(client)


async def test_a_callback_without_the_start_signs_nobody_in(client):
    r = await client.get(
        LOGIN_CALLBACK.href("google"),
        params={"code": "ada@example.com x y z", "state": "forged"},
        follow_redirects=False,
    )
    assert r.headers.get("location") == LOGIN.href(query={"error": "expired"})
    assert not signed_in(client)


async def test_a_callback_for_another_provider_fails(client):
    query = await start(client, "google")
    r = await client.get(
        LOGIN_CALLBACK.href("github"),
        params={"code": "ada@example.com x y z", "state": query["state"]},
        follow_redirects=False,
    )
    assert r.headers.get("location") == LOGIN.href(query={"error": "expired"})


async def test_a_wrong_nonce_fails(client):
    query = await start(client)
    code = f"ada@example.com other {query['code_challenge']} {query['redirect_uri']}"
    r = await client.get(
        LOGIN_CALLBACK.href("google"),
        params={"code": code, "state": query["state"]},
        follow_redirects=False,
    )
    assert r.headers.get("location") == LOGIN.href(query={"error": "failed"})


async def test_a_cancel_at_the_provider_says_so(client):
    query = await start(client)
    r = await client.get(
        LOGIN_CALLBACK.href("google"),
        params={"error": "access_denied", "state": query["state"]},
        follow_redirects=False,
    )
    assert r.headers.get("location") == LOGIN.href(query={"error": "denied"})
    assert "cancelled" in (await client.get(r.headers.get("location"))).text


async def test_github_refuses_a_code(client):
    r = await login(client, email="refuse+ada@example.com", provider="github")
    assert r.headers.get("location") == LOGIN.href(query={"error": "failed"})


async def test_a_failed_discovery_fails_the_sign_in(env):
    class Down(FakeProviders):
        async def get_json(self, url: str, headers: dict[str, str] | None = None) -> Any:
            raise LoginFailed("no answer")

    env.setattr("app.main.Http", Down)
    async with TestClient(bootstrap, request_timeout=5) as client:
        r = await client.post(LOGIN_START.href("google"), data={}, follow_redirects=False)
        assert r.headers.get("location") == LOGIN.href(query={"error": "failed"})


@pytest.mark.parametrize(
    "url", ["//evil.example", "/\\evil.example", "/a\r\nSet-Cookie: x", "a", 3]
)
def test_local_path_keeps_only_a_clean_path_on_this_site(url):
    assert local_path(url, "/home") == "/home"
    assert local_path("/app?tab=2") == "/app?tab=2"


async def test_an_outside_or_broken_next_goes_home(client):
    assert (await login(client, next_url="//evil.example")).headers.get("location") == "/"
    assert (await login(client, next_url="/a\r\nb")).headers.get("location") == "/"
    r = await client.get(LOGIN.href(query={"next": "/a\nb"}), follow_redirects=False)
    assert r.headers.get("location") == "/"


async def test_a_forged_callback_keeps_the_open_sign_in(client):
    query = await start(client)
    r = await client.get(
        LOGIN_CALLBACK.href("google"), params={"error": "x"}, follow_redirects=False
    )
    assert r.headers.get("location") == LOGIN.href(query={"error": "expired"})
    parts = ["ada@example.com", query["nonce"], query["code_challenge"], query["redirect_uri"]]
    r = await client.get(
        LOGIN_CALLBACK.href("google"),
        params={"code": " ".join(parts), "state": query["state"]},
        follow_redirects=False,
    )
    assert r.headers.get("location") == "/"


async def test_the_allow_list_keeps_other_accounts_out(env):
    env.setenv("LOGIN_ALLOWED_EMAILS", "ada@example.com")
    async with TestClient(bootstrap, request_timeout=5) as client:
        r = await login(client, email="bob@example.com")
        assert r.headers.get("location") == LOGIN.href(query={"error": "not_allowed"})
        assert (await login(client)).headers.get("location") == "/"


async def test_github_joins_the_google_user_and_two_users_stay_apart(client, tmp_path):
    await login(client, email="ada@example.com", provider="github")
    await login(client, email="ada@example.com", provider="google")
    await login(client, email="bob@example.com", provider="github")
    assert counts(tmp_path) == (2, 3)


async def test_an_unverified_email_never_joins(client, tmp_path):
    await login(client, email="unverified+victim@example.com", provider="google")
    await login(client, email="victim@example.com", provider="github")
    await login(client, email="unverified+ada@example.com", provider="github")
    assert counts(tmp_path) == (3, 3)


async def test_get_user_reads_the_profile(env, tmp_path):
    async with TestClient(bootstrap, request_timeout=5) as client:
        await login(client, email="unverified+eve@example.com", provider="github")
        await login(client, email="ada@example.com", provider="google")
    async with LiteWriter(tmp_path / "app.sqlite3", schema=schema) as db:
        rows = db.query("SELECT id FROM users ORDER BY id")
        eve, ada = (get_user(db, row[0]) for row in rows)
    assert eve is not None and (eve.email, eve.name) == ("", "eve")
    assert ada is not None and ada.email == "ada@example.com"


async def test_an_active_session_slides(client, monkeypatch):
    await login(client)
    later = time.time() + 8 * 24 * 3600
    monkeypatch.setattr("stario.cookies.time.time", lambda: later)
    r = await client.get("/", follow_redirects=False)
    assert "session=" in str(r.headers.get("set-cookie"))


class Answers(Http):
    def __init__(self, discovery: dict[str, Any], claims: dict[str, Any] | None) -> None:
        self.discovery, self.claims = discovery, claims
        self.sent: tuple[dict[str, str], dict[str, str]] = ({}, {})

    async def get_json(self, url: str, headers: dict[str, str] | None = None) -> Any:
        return self.discovery

    async def post_form(self, url: str, form: dict[str, str], headers: dict[str, str]) -> Any:
        self.sent = (form, headers)
        if self.claims is None:
            return {"access_token": "secret-token"}
        body = base64.urlsafe_b64encode(json.dumps(self.claims).encode()).decode()
        return {"id_token": f"h.{body}.s"}


ISSUER = "https://id.example"
DISCOVERY = {
    "issuer": ISSUER,
    "authorization_endpoint": f"{ISSUER}/auth",
    "token_endpoint": f"{ISSUER}/token",
}
GOOD = {"iss": ISSUER, "aud": "cid", "sub": "1", "exp": time.time() + 60, "nonce": "n"}


@pytest.mark.parametrize(
    ("discovery", "claims", "reason"),
    [
        (DISCOVERY, GOOD | {"iss": GOOGLE}, "iss is"),
        (DISCOVERY, GOOD | {"iss": [ISSUER]}, "iss is"),
        (DISCOVERY, GOOD | {"aud": "another"}, "aud is"),
        (DISCOVERY, GOOD | {"aud": ["cid", "another"]}, "azp is"),
        (DISCOVERY, GOOD | {"exp": time.time() - 1}, "expired"),
        (DISCOVERY, GOOD | {"nonce": "other"}, "nonce"),
        (DISCOVERY, GOOD | {"sub": ""}, "no sub"),
        (DISCOVERY | {"issuer": GOOGLE}, GOOD, "discovery says issuer"),
        (DISCOVERY | {"token_endpoint": "http://id.example/token"}, GOOD, "not HTTPS"),
        (DISCOVERY, None, r"no readable id_token: \['access_token'\]"),
    ],
)
async def test_the_issuer_checks(discovery, claims, reason):
    issuer = OidcIssuer(ISSUER, "cid", "secret", Answers(discovery, claims))
    with pytest.raises(LoginFailed, match=reason) as failed:
        await issuer.identity("code", "https://app.example/cb", Flow("s", "n", "v"))
    assert "secret-token" not in str(failed.value)


def test_an_issuer_needs_https():
    with pytest.raises(ValueError, match="https"):
        OidcIssuer("http://id.example", "cid", "secret", Http())
    OidcIssuer("http://127.0.0.1:9000", "cid", "secret", Http())


async def test_google_accepts_its_issuer_without_the_scheme():
    discovery = DISCOVERY | {"issuer": GOOGLE}
    claims = GOOD | {"iss": "accounts.google.com"}
    google = Google("cid", "secret", Answers(discovery, claims))
    who = await google.identity("code", "https://app.example/cb", Flow("s", "n", "v"))
    assert who.issuer == GOOGLE


async def test_the_issuer_posts_the_secret_when_it_takes_no_basic_auth():
    answers = Answers(
        DISCOVERY | {"token_endpoint_auth_methods_supported": ["client_secret_post"]}, GOOD
    )
    await OidcIssuer(ISSUER, "cid", "secret", answers).identity(
        "code", "https://app.example/cb", Flow("s", "n", "v")
    )
    form, headers = answers.sent
    assert (form["client_id"], form["client_secret"]) == ("cid", "secret")
    assert "Authorization" not in headers


async def test_a_non_ascii_email_is_dropped():
    claims = GOOD | {"email": "\u212aate@x.io", "email_verified": True}
    issuer = OidcIssuer(ISSUER, "cid", "secret", Answers(DISCOVERY, claims))
    who = await issuer.identity("code", "https://app.example/cb", Flow("s", "n", "v"))
    assert who.email == ""


async def test_the_issuer_accepts_good_claims():
    issuer = OidcIssuer(ISSUER, "cid", "secret", Answers(DISCOVERY, GOOD | {"email": "A@x.io"}))
    who = await issuer.identity("code", "https://app.example/cb", Flow("s", "n", "v"))
    assert (who.issuer, who.subject, who.email, who.email_verified) == (
        ISSUER,
        "1",
        "a@x.io",
        False,
    )
