from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import logging

import aiohttp

from twitch_auth import TwitchAuth


TWITCH_EVENTSUB_WEBSOCKET_URL = "wss://eventsub.wss.twitch.tv/ws"
TWITCH_EVENTSUB_SUBSCRIPTIONS_URL = (
    "https://api.twitch.tv/helix/eventsub/subscriptions"
)
RECONNECT_DELAY_SECONDS = 3

logger = logging.getLogger(__name__)


class TwitchChatError(RuntimeError):
    pass


@dataclass(frozen=True)
class TwitchComment:
    message_id: str
    user_id: str
    user_name: str
    text: str

    @classmethod
    def from_eventsub_message(
        cls,
        message: object,
    ) -> TwitchComment | None:
        if not isinstance(message, dict):
            return None

        metadata = message.get("metadata")
        payload = message.get("payload")
        if (
            not isinstance(metadata, dict)
            or metadata.get("message_type") != "notification"
            or metadata.get("subscription_type") != "channel.chat.message"
            or not isinstance(payload, dict)
        ):
            return None

        event = payload.get("event")
        if not isinstance(event, dict):
            return None
        chat_message = event.get("message")
        if not isinstance(chat_message, dict):
            return None

        message_id = event.get("message_id")
        user_id = event.get("chatter_user_id")
        user_name = event.get("chatter_user_name")
        text = chat_message.get("text")
        if not all(
            isinstance(value, str)
            for value in (message_id, user_id, user_name, text)
        ):
            return None

        return cls(
            message_id=message_id,
            user_id=user_id,
            user_name=user_name,
            text=text,
        )


class TwitchChatClient:
    def __init__(
        self,
        auth: TwitchAuth,
        *,
        websocket_url: str = TWITCH_EVENTSUB_WEBSOCKET_URL,
        subscriptions_url: str = TWITCH_EVENTSUB_SUBSCRIPTIONS_URL,
    ) -> None:
        self.auth = auth
        self.websocket_url = websocket_url
        self.subscriptions_url = subscriptions_url
        self.comment_queue: asyncio.Queue[TwitchComment] = asyncio.Queue()

    async def run(self) -> None:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            websocket_url = self.websocket_url
            needs_subscription = True
            while True:
                try:
                    reconnect_url = await self._run_connection(
                        session,
                        websocket_url,
                        needs_subscription=needs_subscription,
                    )
                except asyncio.CancelledError:
                    raise
                except (aiohttp.ClientError, TwitchChatError) as error:
                    logger.warning(
                        "Twitch WebSocket disconnected; retrying: %s",
                        error,
                    )
                    await asyncio.sleep(RECONNECT_DELAY_SECONDS)
                    websocket_url = self.websocket_url
                    needs_subscription = True
                    continue

                if reconnect_url is not None:
                    websocket_url = reconnect_url
                    needs_subscription = False
                    continue

                await asyncio.sleep(RECONNECT_DELAY_SECONDS)
                websocket_url = self.websocket_url
                needs_subscription = True

    async def next_comment(self) -> TwitchComment:
        return await self.comment_queue.get()

    async def _subscribe(
        self,
        session: aiohttp.ClientSession,
        session_id: str,
    ) -> None:
        async with session.post(
            self.subscriptions_url,
            headers={
                "Authorization": f"Bearer {self.auth.access_token}",
                "Client-Id": self.auth.client_id,
                "Content-Type": "application/json",
            },
            json=self.subscription_payload(session_id),
        ) as response:
            if response.status != 202:
                detail = await response.text()
                raise TwitchChatError(
                    "Twitch chat subscription failed "
                    f"(HTTP {response.status}): {detail}"
                )

    def subscription_payload(self, session_id: str) -> dict[str, object]:
        return {
            "type": "channel.chat.message",
            "version": "1",
            "condition": {
                "broadcaster_user_id": self.auth.user_id,
                "user_id": self.auth.user_id,
            },
            "transport": {
                "method": "websocket",
                "session_id": session_id,
            },
        }

    async def _run_connection(
        self,
        session: aiohttp.ClientSession,
        websocket_url: str,
        *,
        needs_subscription: bool,
    ) -> str | None:
        async with session.ws_connect(
            websocket_url,
            heartbeat=20,
        ) as websocket:
            welcome = await websocket.receive_json()
            session_id = self._welcome_session_id(welcome)
            if needs_subscription:
                await self._subscribe(session, session_id)

            async for websocket_message in websocket:
                if websocket_message.type == aiohttp.WSMsgType.TEXT:
                    reconnect_url = await self._handle_message(
                        websocket_message.data
                    )
                    if reconnect_url is not None:
                        return reconnect_url
                    continue
                if websocket_message.type in (
                    aiohttp.WSMsgType.CLOSE,
                    aiohttp.WSMsgType.CLOSED,
                ):
                    break
                if websocket_message.type == aiohttp.WSMsgType.ERROR:
                    raise TwitchChatError(
                        f"Twitch WebSocket error: {websocket.exception()}"
                    )
        return None

    async def _handle_message(self, raw_message: str) -> str | None:
        try:
            message = json.loads(raw_message)
        except json.JSONDecodeError as error:
            raise TwitchChatError("Invalid JSON from Twitch EventSub") from error

        metadata = message.get("metadata") if isinstance(message, dict) else None
        message_type = (
            metadata.get("message_type")
            if isinstance(metadata, dict)
            else None
        )
        if message_type in ("session_keepalive", "session_welcome"):
            return None
        if message_type == "session_reconnect":
            reconnect_url = self._reconnect_url(message)
            if reconnect_url is None:
                raise TwitchChatError(
                    "Twitch sent an invalid WebSocket reconnect message"
                )
            return reconnect_url
        if message_type == "revocation":
            raise TwitchChatError("Twitch revoked the chat subscription")

        comment = TwitchComment.from_eventsub_message(message)
        if comment is not None:
            await self.comment_queue.put(comment)
        return None

    @staticmethod
    def _reconnect_url(message: object) -> str | None:
        if not isinstance(message, dict):
            return None
        payload = message.get("payload")
        if not isinstance(payload, dict):
            return None
        session = payload.get("session")
        if not isinstance(session, dict):
            return None
        reconnect_url = session.get("reconnect_url")
        return reconnect_url if isinstance(reconnect_url, str) else None

    @staticmethod
    def _welcome_session_id(message: object) -> str:
        try:
            message_type = message["metadata"]["message_type"]  # type: ignore[index]
            session_id = message["payload"]["session"]["id"]  # type: ignore[index]
        except (KeyError, TypeError) as error:
            raise TwitchChatError("Invalid Twitch EventSub welcome message") from error

        if message_type != "session_welcome" or not isinstance(session_id, str):
            raise TwitchChatError("Invalid Twitch EventSub welcome message")
        return session_id
