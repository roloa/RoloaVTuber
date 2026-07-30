import json

from twitch_auth import TwitchAuth
from twitch_chat_client import TwitchChatClient, TwitchComment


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
    client = TwitchChatClient(make_auth())

    assert client.subscription_payload("session-1") == {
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


async def test_notification_is_queued() -> None:
    client = TwitchChatClient(make_auth())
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
    client = TwitchChatClient(make_auth())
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
