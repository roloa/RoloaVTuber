import json

import pytest

from twitch_auth import TwitchAuth
from twitch_chat_client import (
    TwitchChatClient,
    TwitchComment,
    TwitchRateLimitError,
    TwitchUnauthorizedError,
)


def make_auth() -> TwitchAuth:
    return TwitchAuth(
        client_id="test-client",
        access_token="test-access",
        refresh_token="test-refresh",
        login="streamer",
        user_id="1234",
        scopes=("user:read:chat",),
        expires_in=3600,
    )


class FakeAuthManager:
    def __init__(self, auth: TwitchAuth | None = None) -> None:
        self.auth = auth or make_auth()
        self.rejected_tokens: list[str] = []

    async def get_auth(self) -> TwitchAuth:
        return self.auth

    async def refresh_after_unauthorized(
        self,
        rejected_access_token: str,
    ) -> TwitchAuth:
        self.rejected_tokens.append(rejected_access_token)
        return self.auth


class FakeResponse:
    def __init__(
        self,
        status: int,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status = status
        self.headers = headers or {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        return None

    async def text(self) -> str:
        return "test response"


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response

    def post(self, *args, **kwargs) -> FakeResponse:
        return self.response


def test_comment_is_parsed_from_chat_notification() -> None:
    message = {
        "metadata": {
            "message_type": "notification",
            "subscription_type": "channel.chat.message",
        },
        "payload": {
            "event": {
                "message_id": "message-1",
                "chatter_user_id": "5678",
                "chatter_user_name": "Viewer",
                "message": {"text": "こんにちは"},
            }
        },
    }

    assert TwitchComment.from_eventsub_message(message) == TwitchComment(
        message_id="message-1",
        user_id="5678",
        user_name="Viewer",
        text="こんにちは",
    )


def test_non_chat_notification_is_ignored() -> None:
    message = {
        "metadata": {
            "message_type": "session_keepalive",
        },
        "payload": {},
    }

    assert TwitchComment.from_eventsub_message(message) is None


def test_subscription_uses_authenticated_users_channel() -> None:
    auth = make_auth()
    client = TwitchChatClient(FakeAuthManager(auth))  # type: ignore[arg-type]

    assert client.subscription_payload("session-1", auth) == {
        "type": "channel.chat.message",
        "version": "1",
        "condition": {
            "broadcaster_user_id": "1234",
            "user_id": "1234",
        },
        "transport": {
            "method": "websocket",
            "session_id": "session-1",
        },
    }


async def test_subscription_401_identifies_rejected_token() -> None:
    auth = make_auth()
    client = TwitchChatClient(FakeAuthManager(auth))  # type: ignore[arg-type]
    session = FakeSession(FakeResponse(401))

    with pytest.raises(TwitchUnauthorizedError) as error:
        await client._subscribe(  # type: ignore[arg-type]
            session,
            "session-1",
            auth,
        )

    assert error.value.access_token == "test-access"


async def test_subscription_429_uses_retry_after_header() -> None:
    auth = make_auth()
    client = TwitchChatClient(FakeAuthManager(auth))  # type: ignore[arg-type]
    session = FakeSession(FakeResponse(429, headers={"Retry-After": "30"}))

    with pytest.raises(TwitchRateLimitError) as error:
        await client._subscribe(  # type: ignore[arg-type]
            session,
            "session-1",
            auth,
        )

    assert error.value.retry_after == 30


async def test_notification_is_queued() -> None:
    client = TwitchChatClient(FakeAuthManager())  # type: ignore[arg-type]
    message = {
        "metadata": {
            "message_type": "notification",
            "subscription_type": "channel.chat.message",
        },
        "payload": {
            "event": {
                "message_id": "message-1",
                "chatter_user_id": "5678",
                "chatter_user_name": "Viewer",
                "message": {"text": "テストコメント"},
            }
        },
    }

    await client._handle_message(json.dumps(message))

    assert await client.next_comment() == TwitchComment(
        message_id="message-1",
        user_id="5678",
        user_name="Viewer",
        text="テストコメント",
    )


async def test_reconnect_message_returns_twitch_reconnect_url() -> None:
    client = TwitchChatClient(FakeAuthManager())  # type: ignore[arg-type]
    message = {
        "metadata": {
            "message_type": "session_reconnect",
        },
        "payload": {
            "session": {
                "reconnect_url": "wss://eventsub.wss.twitch.tv/ws?session=test"
            }
        },
    }

    reconnect_url = await client._handle_message(json.dumps(message))

    assert reconnect_url == (
        "wss://eventsub.wss.twitch.tv/ws?session=test"
    )
