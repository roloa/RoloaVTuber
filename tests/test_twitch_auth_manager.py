import asyncio
import json
from pathlib import Path

from twitch_auth import TwitchAuth
from twitch_auth_manager import TwitchAuthManager


def make_auth(access_token: str = "old-access") -> TwitchAuth:
    return TwitchAuth(
        client_id="test-client",
        access_token=access_token,
        refresh_token=f"{access_token}-refresh",
        login="test-user",
        user_id="1234",
        scopes=("user:read:chat",),
        expires_in=3600,
    )


class FakeAuthenticator:
    def __init__(self, results: list[TwitchAuth]) -> None:
        self.results = results
        self.calls = 0

    async def ensure_auth(
        self,
        client_id: str,
        existing_auth: TwitchAuth | None,
        authorization_callback,
    ) -> TwitchAuth:
        assert client_id == "test-client"
        self.calls += 1
        await asyncio.sleep(0)
        return self.results.pop(0)


def write_app_id(path: Path) -> None:
    path.write_text(
        json.dumps({"client_id": "test-client"}),
        encoding="utf-8",
    )


async def test_manager_validates_once_and_caches_auth(tmp_path: Path) -> None:
    app_id_path = tmp_path / "twitch_app_id.json"
    auth_path = tmp_path / ".roloavt-twitch-auth.json"
    write_app_id(app_id_path)
    authenticator = FakeAuthenticator([make_auth("validated-access")])
    manager = TwitchAuthManager(
        app_id_path=app_id_path,
        auth_path=auth_path,
        authenticator=authenticator,  # type: ignore[arg-type]
        open_browser=False,
    )

    first = await manager.get_auth()
    second = await manager.get_auth()

    assert first.access_token == "validated-access"
    assert second == first
    assert authenticator.calls == 1
    saved = json.loads(auth_path.read_text(encoding="utf-8"))
    assert saved["access_token"] == "validated-access"


async def test_simultaneous_401_responses_refresh_only_once(
    tmp_path: Path,
) -> None:
    app_id_path = tmp_path / "twitch_app_id.json"
    auth_path = tmp_path / ".roloavt-twitch-auth.json"
    write_app_id(app_id_path)
    authenticator = FakeAuthenticator(
        [make_auth("old-access"), make_auth("new-access")]
    )
    manager = TwitchAuthManager(
        app_id_path=app_id_path,
        auth_path=auth_path,
        authenticator=authenticator,  # type: ignore[arg-type]
        open_browser=False,
    )
    await manager.get_auth()

    refreshed = await asyncio.gather(
        manager.refresh_after_unauthorized("old-access"),
        manager.refresh_after_unauthorized("old-access"),
    )

    assert [auth.access_token for auth in refreshed] == [
        "new-access",
        "new-access",
    ]
    assert authenticator.calls == 2
