import json
from pathlib import Path

import httpx

from twitch_auth import (
    TwitchAuth,
    TwitchAuthenticator,
    load_client_id,
    save_auth,
)


def make_auth(**overrides: object) -> TwitchAuth:
    values: dict[str, object] = {
        "client_id": "test-client",
        "access_token": "old-access",
        "refresh_token": "old-refresh",
        "login": "test-user",
        "user_id": "1234",
        "scopes": ("user:read:chat",),
        "expires_in": 3600,
    }
    values.update(overrides)
    return TwitchAuth(**values)  # type: ignore[arg-type]


def test_load_client_id_ignores_other_keys(tmp_path: Path) -> None:
    app_id_path = tmp_path / "twitch_app_id.json"
    app_id_path.write_text(
        json.dumps(
            {
                "client_id": "  test-client  ",
                "access_token": "must-not-be-used",
                "refresh_token": "must-not-be-used",
            }
        ),
        encoding="utf-8",
    )

    assert load_client_id(app_id_path) == "test-client"


def test_save_auth_uses_separate_file_with_restricted_permissions(
    tmp_path: Path,
) -> None:
    app_id_path = tmp_path / "twitch_app_id.json"
    auth_path = tmp_path / ".roloavt-twitch-auth.json"
    original = {"client_id": "test-client", "access_token": "original"}
    app_id_path.write_text(json.dumps(original), encoding="utf-8")

    save_auth(make_auth(), auth_path)

    assert json.loads(app_id_path.read_text(encoding="utf-8")) == original
    saved = json.loads(auth_path.read_text(encoding="utf-8"))
    assert saved["access_token"] == "old-access"
    assert saved["refresh_token"] == "old-refresh"
    assert auth_path.stat().st_mode & 0o777 == 0o600


async def test_valid_existing_token_is_reused() -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url.path == "/oauth2/validate"
        assert request.headers["Authorization"] == "OAuth old-access"
        return httpx.Response(
            200,
            json={
                "client_id": "test-client",
                "login": "test-user",
                "user_id": "1234",
                "scopes": ["user:read:chat"],
                "expires_in": 3000,
            },
        )

    authenticator = TwitchAuthenticator(
        transport=httpx.MockTransport(handle_request),
    )
    auth = await authenticator.ensure_auth(
        "test-client",
        make_auth(),
        lambda _uri, _code: None,
    )

    assert auth.access_token == "old-access"
    assert auth.refresh_token == "old-refresh"
    assert auth.expires_in == 3000
    assert len(requests) == 1


async def test_invalid_token_is_refreshed_and_validated() -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/oauth2/validate":
            authorization = request.headers["Authorization"]
            if authorization == "OAuth old-access":
                return httpx.Response(401, json={"message": "invalid access token"})
            assert authorization == "OAuth new-access"
            return httpx.Response(
                200,
                json={
                    "client_id": "test-client",
                    "login": "test-user",
                    "user_id": "1234",
                    "scopes": ["user:read:chat"],
                    "expires_in": 4000,
                },
            )
        if request.url.path == "/oauth2/token":
            assert b"refresh_token=old-refresh" in request.read()
            return httpx.Response(
                200,
                json={
                    "access_token": "new-access",
                    "refresh_token": "new-refresh",
                    "expires_in": 4000,
                    "scope": ["user:read:chat"],
                    "token_type": "bearer",
                },
            )
        raise AssertionError(f"Unexpected request: {request.url}")

    authenticator = TwitchAuthenticator(
        transport=httpx.MockTransport(handle_request),
    )
    auth = await authenticator.ensure_auth(
        "test-client",
        make_auth(),
        lambda _uri, _code: None,
    )

    assert auth.access_token == "new-access"
    assert auth.refresh_token == "new-refresh"
    assert [request.url.path for request in requests] == [
        "/oauth2/validate",
        "/oauth2/token",
        "/oauth2/validate",
    ]


async def test_device_flow_waits_then_returns_validated_auth() -> None:
    token_attempts = 0
    authorization: list[tuple[str, str]] = []

    async def no_sleep(_seconds: float) -> None:
        return None

    def handle_request(request: httpx.Request) -> httpx.Response:
        nonlocal token_attempts
        if request.url.path == "/oauth2/device":
            body = request.read()
            assert b"client_id=test-client" in body
            assert b"user%3Aread%3Achat" in body
            return httpx.Response(
                200,
                json={
                    "device_code": "device-code",
                    "expires_in": 1800,
                    "interval": 1,
                    "user_code": "ABCD1234",
                    "verification_uri": "https://www.twitch.tv/activate",
                },
            )
        if request.url.path == "/oauth2/token":
            token_attempts += 1
            if token_attempts == 1:
                return httpx.Response(
                    400,
                    json={"status": 400, "message": "authorization_pending"},
                )
            return httpx.Response(
                200,
                json={
                    "access_token": "device-access",
                    "refresh_token": "device-refresh",
                    "expires_in": 14400,
                    "scope": ["user:read:chat"],
                    "token_type": "bearer",
                },
            )
        if request.url.path == "/oauth2/validate":
            return httpx.Response(
                200,
                json={
                    "client_id": "test-client",
                    "login": "test-user",
                    "user_id": "1234",
                    "scopes": ["user:read:chat"],
                    "expires_in": 14000,
                },
            )
        raise AssertionError(f"Unexpected request: {request.url}")

    authenticator = TwitchAuthenticator(
        transport=httpx.MockTransport(handle_request),
        sleep=no_sleep,
    )
    auth = await authenticator.ensure_auth(
        "test-client",
        None,
        lambda uri, code: authorization.append((uri, code)),
    )

    assert authorization == [
        ("https://www.twitch.tv/activate", "ABCD1234"),
    ]
    assert token_attempts == 2
    assert auth.access_token == "device-access"
    assert auth.refresh_token == "device-refresh"
