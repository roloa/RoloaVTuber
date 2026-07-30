import asyncio

from twitch_auth import DEFAULT_AUTH_PATH, load_auth
from twitch_chat_client import TwitchChatClient, TwitchChatError


async def main() -> None:
    auth = load_auth(DEFAULT_AUTH_PATH)
    if auth is None:
        raise TwitchChatError(
            "Twitch認証情報がありません。先にlaunch_twitch_auth.commandを実行してください。"
        )

    client = TwitchChatClient(auth)
    receiver_task = asyncio.create_task(
        client.run(),
        name="twitch-chat-receiver",
    )
    print(f"Twitchコメントを待っています: {auth.login}", flush=True)

    try:
        while True:
            comment_task = asyncio.create_task(client.next_comment())
            done, _ = await asyncio.wait(
                {receiver_task, comment_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if receiver_task in done:
                comment_task.cancel()
                await asyncio.gather(comment_task, return_exceptions=True)
                receiver_task.result()

            comment = comment_task.result()
            print(f"{comment.user_name}: {comment.text}", flush=True)
    finally:
        receiver_task.cancel()
        await asyncio.gather(receiver_task, return_exceptions=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except TwitchChatError as error:
        print(f"Twitchコメント受信エラー: {error}")
        raise SystemExit(1)
