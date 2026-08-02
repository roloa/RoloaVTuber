import asyncio
import logging
from pathlib import Path

import httpx

from twitch_auth import (
    DEFAULT_APP_ID_PATH,
    DEFAULT_AUTH_PATH,
    TwitchAuth,
    TwitchAuthError,
    TwitchAuthenticator,
    load_auth,
    load_client_id,
    save_auth,
    show_authorization,
)


VALIDATION_INTERVAL_SECONDS = 60 * 60
VALIDATION_RETRY_SECONDS = 60

logger = logging.getLogger(__name__)


class TwitchAuthManager:
    def __init__(
        self,
        *,
        app_id_path: Path = DEFAULT_APP_ID_PATH,
        auth_path: Path = DEFAULT_AUTH_PATH,
        authenticator: TwitchAuthenticator | None = None,
        open_browser: bool = True,
        validation_interval: float = VALIDATION_INTERVAL_SECONDS,
    ) -> None:
        self.app_id_path = app_id_path
        self.auth_path = auth_path
        self.authenticator = authenticator or TwitchAuthenticator()
        self.open_browser = open_browser
        self.validation_interval = validation_interval
        self._auth = load_auth(auth_path)
        self._validated = False
        self._lock = asyncio.Lock()

    async def get_auth(self) -> TwitchAuth:
        if self._auth is not None and self._validated:
            return self._auth
        return await self._ensure_valid()

    async def refresh_after_unauthorized(
        self,
        rejected_access_token: str,
    ) -> TwitchAuth:
        async with self._lock:
            if (
                self._auth is not None
                and self._validated
                and self._auth.access_token != rejected_access_token
            ):
                return self._auth
            self._validated = False
            return await self._ensure_valid_locked()

    async def validate_now(self) -> TwitchAuth:
        async with self._lock:
            self._validated = False
            return await self._ensure_valid_locked()

    async def run(self) -> None:
        delay = self.validation_interval
        while True:
            await asyncio.sleep(delay)
            try:
                auth = await self.validate_now()
                logger.info("Twitch authentication validated: %s", auth.login)
                delay = self.validation_interval
            except asyncio.CancelledError:
                raise
            except (TwitchAuthError, httpx.HTTPError, OSError) as error:
                logger.error("Twitch authentication validation failed: %s", error)
                delay = VALIDATION_RETRY_SECONDS

    async def _ensure_valid(self) -> TwitchAuth:
        async with self._lock:
            if self._auth is not None and self._validated:
                return self._auth
            return await self._ensure_valid_locked()

    async def _ensure_valid_locked(self) -> TwitchAuth:
        client_id = load_client_id(self.app_id_path)
        auth = await self.authenticator.ensure_auth(
            client_id,
            self._auth,
            lambda uri, code: show_authorization(
                uri,
                code,
                open_browser=self.open_browser,
            ),
        )
        save_auth(auth, self.auth_path)
        self._auth = auth
        self._validated = True
        return auth
