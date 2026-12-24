# Cloud hosts

Checked against stario-aiwire 0.4.0. The model is the host's own id. Credentials are found
as the cloud's SDK finds them and refreshed 5 minutes before they expire; none found
raises `CredentialError` (an `AIWireError`). Each function takes the provider settings.

- `ai.azure(resource=None, *, base_url=None, api_key=None, token=None, api="responses")`:
  Azure OpenAI v1; the model is the deployment name. URL: `base_url`, else
  `AZURE_OPENAI_ENDPOINT`, else `resource` or `AZURE_OPENAI_RESOURCE`. Auth: `api_key`,
  `token` (a str or a function), `AZURE_OPENAI_API_KEY`, else Entra ID (`AZURE_TENANT_ID`,
  `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`), else the managed identity.
- `ai.azure_anthropic(resource=None, *, base_url=None, api_key=None, token=None, betas=(),
  anthropic_version="2026-10-21")`:
  Claude in Foundry: `ANTHROPIC_FOUNDRY_BASE_URL`, `_RESOURCE`, `_API_KEY`, else Entra ID.
- `ai.bedrock(region=None, *, api_key=None, credentials=None, profile=None,
  access_key=None, secret_key=None, session_token=None, base_url=None, betas=(),
  anthropic_version="bedrock-2023-05-31")`: Claude
  on Bedrock (`global.anthropic.claude-opus-5-5`). Region: `AWS_REGION`,
  `AWS_DEFAULT_REGION`, the profile's. Auth: `api_key` or `AWS_BEARER_TOKEN_BEDROCK`, else
  SigV4 keys from `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`, `~/.aws` (`profile`,
  `AWS_PROFILE`), ECS or EC2.
- `ai.vertex(project=None, region=None, *, publisher="google", token=None,
  credentials=None, base_url=None, betas=(), anthropic_version="vertex-2023-10-16")`: Gemini,
  or Claude with
  `publisher="anthropic"`. Project: `GOOGLE_CLOUD_PROJECT` (Claude also
  `ANTHROPIC_VERTEX_PROJECT_ID`); region: `GOOGLE_CLOUD_LOCATION`, `CLOUD_ML_REGION`, else
  `global`. Auth: `token`, a key file (`credentials=` path or dict), else Application
  Default Credentials (`GOOGLE_APPLICATION_CREDENTIALS`, gcloud's file, the metadata server).
- Azure, Foundry, Bedrock and Vertex raise for a missing endpoint, region or project when
  made, and for missing credentials at the first call.
- Claude on Bedrock, Vertex and Foundry offers what Anthropic offers, less `models()`;
  `temperature` works on Bedrock and Vertex. Gemini on Vertex and Azure OpenAI offer what
  their vendor offers. No cloud host has `provider.batches`.

## Databricks

- `ai.databricks(host=None, *, api="chat", gateway=False, base_url=None, token=None,
  client_id=None, client_secret=None, profile=None, betas=())`. A missing host or missing
  credentials raise when it is made.
- The model is the serving endpoint (`databricks-claude-sonnet-5`) or a gateway name
  (`system.ai.claude-opus-5-5`).
- `api="chat"` (Chat Completions, and `embed`) and `api="responses"` (OpenAI's models) use
  `/serving-endpoints`, or the AI Gateway (`/ai-gateway/mlflow/v1`) with `gateway=True`.
  `"open-responses"` (the other models) uses `/serving-endpoints`. `"anthropic"` and
  `"gemini"` always use the AI Gateway (`/ai-gateway/anthropic`, `/ai-gateway/gemini`);
  `gateway=` does not change them.
- Claude Opus, Sonnet and Haiku 5.5 take only `api="anthropic"`, with the gateway name:
  `ai.databricks(api="anthropic").model("system.ai.claude-opus-5-5")`. A job:
  `sync.connect("databricks:system.ai.claude-opus-5-5", settings={"api": "anthropic"})`.
- One system message, first. `models()` and `provider.batches` raise.
- Workspace: `host`, `DATABRICKS_HOST`, the profile's `host`, or the notebook's.
- Token, in order: `token`, `DATABRICKS_TOKEN`, `DATABRICKS_CLIENT_ID` and
  `DATABRICKS_CLIENT_SECRET` (a Databricks App has them), `ARM_TENANT_ID`, `ARM_CLIENT_ID`,
  `ARM_CLIENT_SECRET`, a `~/.databrickscfg` profile (`DATABRICKS_CONFIG_PROFILE`), the
  notebook or job's own token, a serving endpoint's token file.

## A Databricks App that calls as the signed-in user

Databricks sends the user's token in `x-forwarded-access-token` (the app needs the
`model-serving` scope). One provider sends the token a context variable holds; each handler
sets it. Work with no request (a background job, a title for a saved note) has no user
token (`user_token.get` raises `LookupError`): it uses a second provider with the app's own
service principal. Both come from one `provider()`; `token=` is a keyword at the call site,
so `vendor.like` keeps it (fake `wire="anthropic"` for `api="anthropic"`, `"chat"` for the
default).

```python
from contextvars import ContextVar
from typing import Any

import stario_aiwire as ai

user_token: ContextVar[str] = ContextVar("user_token")


def provider(**settings: Any) -> ai.Provider:
    return ai.databricks(api="anthropic", **settings)


# in bootstrap:
async with provider(token=user_token.get) as as_user, provider() as as_app:
    ...  # pages get as_user's models; jobs and titles get as_app's
# in each handler, before a model call:
user_token.set(c.req.headers.get("x-forwarded-access-token") or "")
```

In tests, `monkeypatch.setattr("app.main.provider", vendor.like)`:

```python
# tests/test_user_token.py
async def test_the_call_carries_the_users_token(client, vendor):
    vendor.add("Hi.")
    await client.post(
        "/chat", json={"question": "Hi"}, headers={"x-forwarded-access-token": "alice"}
    )
    assert vendor.last.headers["authorization"] == "Bearer alice"
```
