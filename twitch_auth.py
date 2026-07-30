from __future__ import annotations

import argparse
import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import tempfile
import webbrowser

import httpx


TWITCH_ID_BASE_URL = "https://id.twitch.tv"
DEFAULT_APP_ID_PATH = Path.home() / "twitch_app_id.json"
DEFAULT_AUTH_PATH = Path.home() / ".roloavt-twitch-auth.json"
REQUIRED_SCOPES = ("user:read:chat",)
DEVICE_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:device_code"

AuthorizationCallback = Callable[[str, str], None]
SleepCallback = Callable[[float], Awaitable[None]]


class TwitchAuthError(RuntimeError):
    pass


@dataclass(frozen=True)
class TwitchAuth:
    client_id: str
    access_token: str
    refresh_token: str
    login: str
    user_id: str
    scopes: tuple[str, ...]
    expires_in: int

    @classmethod
    def from_json(cls, data: object) -> TwitchAuth | None:
        if not isinstance(data, dict):
            return None

        required_strings = (
            "client_id",
            "access_token",
            "refresh_token",
            "login",
            "user_id",
        )
        values = {key: data.get(key) for key in required_strings}
        scopes = data.get("scopes")
        expires_in = data.get("expires_in", 0)
        if (
            any(not isinstance(value, str) or not value for value in values.values())
            or not isinstance(scopes, list)
            or not all(isinstance(scope, str) for scope in scopes)
            or not isinstance(expires_in, int)
        ):
            return None

        return cls(
            client_id=values["client_id"],
            access_token=values["access_token"],
            refresh_token=values["refresh_token"],
            login=values["login"],
            user_id=values["user_id"],
            scopes=tuple(scopes),
            expires_in=expires_in,
        )

    def to_json(self) -> dict[str, object]:
        return {
            "client_id": self.client_id,
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "login": self.login,
            "user_id": self.user_id,
            "scopes": list(self.scopes),
            "expires_in": self.expires_in,
            "updated_at": datetime.now(UTC).isoformat(),
        }


def load_client_id(path: Path = DEFAULT_APP_ID_PATH) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise TwitchAuthError(f"Twitchアプリ設定が見つかりません: {path}") from error
    except (OSError, json.JSONDecodeError) as error:
        raise TwitchAuthError(f"Twitchアプリ設定を読み込めません: {path}") from error

    client_id = data.get("client_id") if isinstance(data, dict) else None
    if not isinstance(client_id, str) or not client_id.strip():
        raise TwitchAuthError(
            f"Twitchアプリ設定に有効なclient_idがありません: {path}"
        )
    return client_id.strip()


def load_auth(path: Path = DEFAULT_AUTH_PATH) -> TwitchAuth | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError):
        return None
    return TwitchAuth.from_json(data)


def save_auth(auth: TwitchAuth, path: Path = DEFAULT_AUTH_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    temporary_path = Path(temporary_name)
    try:
        os.fchmod(file_descriptor, 0o600)
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as file:
            json.dump(
                auth.to_json(),
                file,
                ensure_ascii=False,
                indent=2,
            )
            file.write("\n")
        os.replace(temporary_path, path)
        path.chmod(0o600)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise


class TwitchAuthenticator:
    def __init__(
        self,
        *,
        base_url: str = TWITCH_ID_BASE_URL,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: SleepCallback = asyncio.sleep,
    ) -> None:
        self.base_url = base_url
        self.transport = transport
        self.sleep = sleep

    async def ensure_auth(
        self,
        client_id: str,
        existing_auth: TwitchAuth | None,
        authorization_callback: AuthorizationCallback,
    ) -> TwitchAuth:
        async with httpx.AsyncClient(
            base_url=self.base_url,
            transport=self.transport,
            timeout=15.0,
        ) as client:
            if existing_auth is not None and existing_auth.client_id == client_id:
                validation = await self._validate(client, existing_auth.access_token)
                if self._validation_is_usable(validation, client_id):
                    return self._auth_from_validation(
                        client_id,
                        existing_auth.access_token,
                        existing_auth.refresh_token,
                        validation,
                    )

                refreshed = await self._refresh(
                    client,
                    client_id,
                    existing_auth.refresh_token,
                )
                if refreshed is not None:
                    validation = await self._validate(
                        client,
                        refreshed["access_token"],
                    )
                    if self._validation_is_usable(validation, client_id):
                        return self._auth_from_validation(
                            client_id,
                            refreshed["access_token"],
                            refreshed["refresh_token"],
                            validation,
                        )

            return await self._authorize_device(
                client,
                client_id,
                authorization_callback,
            )

    async def _validate(
        self,
        client: httpx.AsyncClient,
        access_token: str,
    ) -> dict[str, object] | None:
        response = await client.get(
            "/oauth2/validate",
            headers={"Authorization": f"OAuth {access_token}"},
        )
        if response.status_code == 401:
            return None
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else None

    async def _refresh(
        self,
        client: httpx.AsyncClient,
        client_id: str,
        refresh_token: str,
    ) -> dict[str, str] | None:
        response = await client.post(
            "/oauth2/token",
            data={
                "client_id": client_id,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
        )
        if response.status_code in (400, 401):
            return None
        response.raise_for_status()
        data = response.json()
        access_token = data.get("access_token") if isinstance(data, dict) else None
        new_refresh_token = (
            data.get("refresh_token") if isinstance(data, dict) else None
        )
        if not isinstance(access_token, str) or not isinstance(
            new_refresh_token,
            str,
        ):
            raise TwitchAuthError("Twitchのトークン更新応答が不正です")
        return {
            "access_token": access_token,
            "refresh_token": new_refresh_token,
        }

    async def _authorize_device(
        self,
        client: httpx.AsyncClient,
        client_id: str,
        authorization_callback: AuthorizationCallback,
    ) -> TwitchAuth:
        device_response = await client.post(
            "/oauth2/device",
            data={
                "client_id": client_id,
                "scopes": " ".join(REQUIRED_SCOPES),
            },
        )
        device_response.raise_for_status()
        device_data = device_response.json()
        try:
            device_code = str(device_data["device_code"])
            user_code = str(device_data["user_code"])
            verification_uri = str(device_data["verification_uri"])
            expires_in = int(device_data["expires_in"])
            interval = int(device_data["interval"])
        except (KeyError, TypeError, ValueError) as error:
            raise TwitchAuthError("Twitchのデバイス認証応答が不正です") from error

        authorization_callback(verification_uri, user_code)
        deadline = asyncio.get_running_loop().time() + expires_in
        polling_interval = max(interval, 1)

        while asyncio.get_running_loop().time() < deadline:
            await self.sleep(polling_interval)
            token_response = await client.post(
                "/oauth2/token",
                data={
                    "client_id": client_id,
                    "scopes": " ".join(REQUIRED_SCOPES),
                    "device_code": device_code,
                    "grant_type": DEVICE_GRANT_TYPE,
                },
            )
            if token_response.status_code == 400:
                message = token_response.json().get("message", "")
                if message == "authorization_pending":
                    continue
                if message == "slow_down":
                    polling_interval += 5
                    continue
                raise TwitchAuthError(f"Twitchデバイス認証に失敗しました: {message}")

            token_response.raise_for_status()
            token_data = token_response.json()
            access_token = token_data.get("access_token")
            refresh_token = token_data.get("refresh_token")
            if not isinstance(access_token, str) or not isinstance(
                refresh_token,
                str,
            ):
                raise TwitchAuthError("Twitchのトークン取得応答が不正です")

            validation = await self._validate(client, access_token)
            if not self._validation_is_usable(validation, client_id):
                raise TwitchAuthError(
                    "取得したTwitchトークンを検証できないか、必要な権限がありません"
                )
            return self._auth_from_validation(
                client_id,
                access_token,
                refresh_token,
                validation,
            )

        raise TwitchAuthError("Twitchデバイス認証の有効時間が切れました")

    @staticmethod
    def _validation_is_usable(
        validation: dict[str, object] | None,
        client_id: str,
    ) -> bool:
        if validation is None or validation.get("client_id") != client_id:
            return False
        scopes = validation.get("scopes")
        return isinstance(scopes, list) and set(REQUIRED_SCOPES).issubset(scopes)

    @staticmethod
    def _auth_from_validation(
        client_id: str,
        access_token: str,
        refresh_token: str,
        validation: dict[str, object],
    ) -> TwitchAuth:
        login = validation.get("login")
        user_id = validation.get("user_id")
        scopes = validation.get("scopes")
        expires_in = validation.get("expires_in")
        if (
            not isinstance(login, str)
            or not isinstance(user_id, str)
            or not isinstance(scopes, list)
            or not all(isinstance(scope, str) for scope in scopes)
            or not isinstance(expires_in, int)
        ):
            raise TwitchAuthError("Twitchのトークン検証応答が不正です")
        return TwitchAuth(
            client_id=client_id,
            access_token=access_token,
            refresh_token=refresh_token,
            login=login,
            user_id=user_id,
            scopes=tuple(scopes),
            expires_in=expires_in,
        )


def show_authorization(
    verification_uri: str,
    user_code: str,
    *,
    open_browser: bool,
) -> None:
    print("Twitchの認証が必要です。")
    print(f"認証ページ: {verification_uri}")
    print(f"認証コード: {user_code}")
    if open_browser:
        webbrowser.open(verification_uri)


async def run(
    *,
    app_id_path: Path = DEFAULT_APP_ID_PATH,
    auth_path: Path = DEFAULT_AUTH_PATH,
    open_browser: bool = True,
) -> TwitchAuth:
    client_id = load_client_id(app_id_path)
    existing_auth = load_auth(auth_path)
    authenticator = TwitchAuthenticator()
    auth = await authenticator.ensure_auth(
        client_id,
        existing_auth,
        lambda uri, code: show_authorization(
            uri,
            code,
            open_browser=open_browser,
        ),
    )
    save_auth(auth, auth_path)
    return auth


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="RoloaVTuberで使うTwitchユーザートークンを準備します。",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="認証ページを自動的にブラウザで開きません。",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        auth = asyncio.run(run(open_browser=not args.no_browser))
    except (TwitchAuthError, httpx.HTTPError, OSError) as error:
        print(f"Twitch認証エラー: {error}")
        return 1

    print(f"Twitch認証を確認しました: {auth.login}")
    print(f"認証情報の保存先: {DEFAULT_AUTH_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
