"""Owner-only relay: list the bot's groups and post into a chosen one.

The bot token never leaves the deployment. The owner private-messages
the bot ``/chats`` to see the groups it belongs to, then
``/send <number|@username> <text>`` to post there as the bot.

Relay commands are restricted to ``OWNER_USER_ID`` (the owner's numeric
Telegram user id, see ``/myid``). Without that check, anyone who found
the bot could spam every group it sits in, so relay stays disabled
until the owner id is configured.
"""

from __future__ import annotations

import os
import re

from index import KnownChat

SEND_USAGE = (
    "用法：/send 编号 内容\n"
    "先发 /chats 看编号，例如：/send 2 大家好，今晚有球赛\n"
    "也可以用群的 @用户名：/send @example 大家好"
)


def owner_user_id(env: dict | None = None) -> int | None:
    raw = (env if env is not None else os.environ).get("OWNER_USER_ID", "")
    raw = str(raw).strip()
    return int(raw) if raw.isdigit() else None


def is_owner(user_id: int | None, env: dict | None = None) -> bool:
    owner = owner_user_id(env)
    return owner is not None and user_id == owner


def parse_send_text(text: str) -> tuple[str, str] | None:
    """``/send 2 hello world`` -> ``("2", "hello world")``.

    Splits on the first two whitespace runs only, so the relayed text
    keeps its own spacing and line breaks.
    """
    parts = re.split(r"\s+", (text or "").strip(), maxsplit=2)
    if len(parts) < 3 or not parts[0].startswith("/send"):
        return None
    selector, body = parts[1].strip(), parts[2].strip()
    if not selector or not body:
        return None
    return selector, body


def resolve_chat(selector: str, chats: list[KnownChat]) -> KnownChat | None:
    """Pick a chat by 1-based number from /chats, @username, or exact title."""
    selector = selector.strip()
    if selector.isdigit():
        position = int(selector)
        if 1 <= position <= len(chats):
            return chats[position - 1]
        return None
    if selector.startswith("@"):
        wanted = selector[1:].lower()
        for chat in chats:
            if (chat.username or "").lower() == wanted:
                return chat
        return None
    matches = [chat for chat in chats if chat.title == selector]
    return matches[0] if len(matches) == 1 else None


def format_chats(chats: list[KnownChat]) -> str:
    if not chats:
        return (
            "我暂时还不知道自己在哪些群里。\n"
            "把我拉进群后，在群里随便发一条消息（或把我移出再重新拉进来），"
            "我就能记住这个群，之后 /chats 就能列出来。"
        )
    lines = ["📂 我所在的群组（用 /send 编号 内容 发消息）：", ""]
    for number, chat in enumerate(chats, start=1):
        handle = f" @{chat.username}" if chat.username else ""
        lines.append(
            f"{number}. {chat.title}{handle}（已索引 {chat.message_count} 条）"
        )
    lines.append("")
    lines.append("例如：/send 1 大家好")
    return "\n".join(lines)
