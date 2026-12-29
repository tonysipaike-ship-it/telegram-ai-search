"""AI Telegram Search Bot.

Search modes:
- ``all`` (default, 万能搜): Telegram channels/groups + web, merged
- ``telegram``: Telegram resources only
- ``web``: plain web search for anything

Send a keyword for universal search, ``/tg`` / ``/web`` / ``/all`` to pick
a mode, or use the buttons under a result to re-run in another mode.

Group indexing: messages in groups the bot belongs to are indexed
locally (see ``index.py``) and included in universal search;
``/find <keyword>`` searches only those groups. Disable privacy mode
in @BotFather and re-add the bot to a group for it to see all messages.

Owner relay (see ``relay.py``): the owner private-messages ``/chats``
to list the bot's groups and ``/send <number> <text>`` to post into
one. Restricted to ``OWNER_USER_ID``; ``/myid`` shows your own id.
"""

from __future__ import annotations

import asyncio
import logging
import os

import requests
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from index import MessageIndex, message_link
from relay import SEND_USAGE, format_chats, is_owner, owner_user_id, parse_send_text, resolve_chat
from search import format_results, search_web
from summarize import SummarizeError, ai_configured, format_summary, summarize_results

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

WELCOME = (
    "🔍 AI 万能搜已启动\n\n"
    "直接发送关键词：万能搜（群组索引 + Telegram 资源 + 全网）\n"
    "/find 关键词：只搜机器人所在群组里索引到的资源\n"
    "/tg 关键词：只搜 Telegram 资源\n"
    "/web 关键词：只搜全网任意内容\n\n"
    "结果下方有按钮，可以一键切换模式重搜。\n\n"
    "主人私聊可用：/chats 列出我所在的群，/send 编号 内容 发消息到群里。"
)

MODE_LABELS = {"all": "🔎 万能搜", "group": "📂 群组资源", "telegram": "✈️ Telegram 资源", "web": "🌐 全网"}

index = MessageIndex()


def switch_button(mode: str) -> InlineKeyboardMarkup:
    labels = {"all": "🔎 万能搜", "group": "📂 群组", "telegram": "✈️ Telegram", "web": "🌐 全网"}
    buttons = [
        InlineKeyboardButton(labels[m], callback_data=f"mode:{m}")
        for m in ("all", "group", "telegram", "web") if m != mode
    ]
    return InlineKeyboardMarkup([buttons[:2], buttons[2:]])


async def run_search(status, query: str, mode: str) -> None:
    """Search and edit ``status`` message with the outcome."""
    indexed = index.search(query) if mode in ("all", "group") else []
    if mode == "group":
        if not indexed:
            await status.edit_text(
                "群组索引里暂时没有相关资源。把机器人拉进群并关闭隐私模式后，"
                "群里的新消息会被索引，之后就能搜到了。",
                reply_markup=switch_button(mode),
            )
        else:
            body = "\n\n".join(m.format() for m in indexed)
            await status.edit_text(
                f"{MODE_LABELS[mode]} · {query}\n\n{body}"[:4000],
                reply_markup=switch_button(mode),
            )
        return

    try:
        # search_web does blocking HTTP; keep the event loop free so other
        # users' messages are still handled while this search runs.
        results = await asyncio.to_thread(search_web, query, mode=mode)
    except requests.RequestException:
        logger.exception("Search request failed for query %r", query)
        await status.edit_text("搜索服务暂时不可用，请稍后再试。")
        return
    except Exception:
        logger.exception("Unexpected error while searching for %r", query)
        await status.edit_text("搜索时出了点问题，请换个关键词再试。")
        return

    if not results and not indexed:
        await status.edit_text(
            f"在{MODE_LABELS[mode]}里暂时没有找到结果，换个关键词或切换模式试试。",
            reply_markup=switch_button(mode),
        )
        return

    indexed_block = ""
    if indexed:
        indexed_block = "📂 群组资源\n" + "\n\n".join(
            m.format() for m in indexed[:4]
        ) + "\n\n"

    shown_query = query if len(query) <= 50 else query[:50] + "…"
    header = f"{MODE_LABELS[mode]} · {shown_query}\n\n"
    if ai_configured():
        try:
            summary = await asyncio.to_thread(summarize_results, query, results)
            await status.edit_text(
                (header + indexed_block + format_summary(summary, results))[:4000],
                reply_markup=switch_button(mode),
            )
            return
        except SummarizeError:
            logger.exception("AI summarisation failed; falling back to plain results")

    await status.edit_text(
        (header + indexed_block + format_results(results))[:4000],
        reply_markup=switch_button(mode),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_message is not None:
        await update.effective_message.reply_text(WELCOME)


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE,
                         mode: str) -> None:
    message = update.effective_message
    if message is None:
        return
    query = " ".join(context.args or []).strip()
    if len(query) < 2:
        command = {"all": "all", "group": "find", "telegram": "tg", "web": "web"}[mode]
        await message.reply_text(f"用法：/{command} 关键词（至少 2 个字符）")
        return
    context.user_data["last_query"] = query
    status = await message.reply_text("🔎 正在搜索，请稍候……")
    await run_search(status, query, mode)


async def tg_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await search_command(update, context, "telegram")


async def web_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await search_command(update, context, "web")


async def all_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await search_command(update, context, "all")


async def find_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await search_command(update, context, "group")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_message is None:
        return
    messages, groups = index.stats()
    await update.effective_message.reply_text(
        f"📂 已索引 {groups} 个群组的 {messages} 条消息。"
    )


async def myid_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if message is None or user is None:
        return
    await message.reply_text(
        f"你的 Telegram 用户 ID 是：{user.id}\n"
        "把它填到部署环境的 OWNER_USER_ID 里，重启后你就能私聊我用 "
        "/chats 和 /send 了。"
    )


async def _owner_only(update: Update) -> bool:
    """True if this is the owner in a private chat; explains otherwise."""
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if message is None or chat is None or user is None:
        return False
    if chat.type != ChatType.PRIVATE:
        await message.reply_text("这个命令请私聊我使用。")
        return False
    if owner_user_id() is None:
        await message.reply_text(
            "转发功能还没启用：先发 /myid 拿到你的用户 ID，"
            "填到部署环境的 OWNER_USER_ID 里再重启我。"
        )
        return False
    if not is_owner(user.id):
        await message.reply_text("这个命令只有机器人主人能用。")
        return False
    return True


async def chats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _owner_only(update):
        return
    await update.effective_message.reply_text(format_chats(index.chats()))


async def send_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _owner_only(update):
        return
    message = update.effective_message
    parsed = parse_send_text(message.text or "")
    if parsed is None:
        await message.reply_text(SEND_USAGE)
        return
    selector, body = parsed
    chats = index.chats()
    target = resolve_chat(selector, chats)
    if target is None:
        await message.reply_text(
            f"找不到「{selector}」这个群。先发 /chats 看编号，再用 /send 编号 内容。"
        )
        return
    try:
        sent = await context.bot.send_message(chat_id=target.chat_id, text=body)
    except TelegramError:
        logger.exception("Relay to chat %s failed", target.chat_id)
        await message.reply_text(
            f"发到「{target.title}」失败了：我可能已被移出群，"
            "或在频道里不是管理员。确认后重试。"
        )
        return
    link = message_link(target.chat_id, target.username, sent.message_id)
    await message.reply_text(f"✅ 已发到「{target.title}」\n{link}")


async def track_membership(update: Update,
                           context: ContextTypes.DEFAULT_TYPE) -> None:
    """Remember groups the bot joins; forget ones it is removed from."""
    member = update.my_chat_member
    if member is None:
        return
    chat = member.chat
    status = member.new_chat_member.status
    if status in ("member", "administrator", "creator"):
        index.remember_chat(
            chat.id, chat.title or chat.full_name or "未命名群组", chat.username
        )
        logger.info("Joined chat %s (%s)", chat.id, chat.title)
    elif status in ("left", "kicked"):
        index.forget_chat(chat.id)
        logger.info("Removed from chat %s (%s)", chat.id, chat.title)


async def index_group_message(update: Update,
                              context: ContextTypes.DEFAULT_TYPE) -> None:
    """Remember group messages so they can be searched later."""
    message = update.effective_message
    chat = update.effective_chat
    if message is None or chat is None:
        return
    parts = [message.text or message.caption or ""]
    for attachment in (message.document, message.video, message.audio):
        if attachment is not None and getattr(attachment, "file_name", None):
            parts.append(attachment.file_name)
    index.add(
        chat_id=chat.id,
        chat_title=chat.title or chat.full_name or "未命名群组",
        chat_username=chat.username,
        message_id=message.message_id,
        text="\n".join(p for p in parts if p),
        date=message.date,
    )


async def search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or not message.text:
        return

    query = message.text.strip()
    if len(query) < 2:
        await message.reply_text("关键词太短了，至少输入 2 个字符试试。")
        return

    context.user_data["last_query"] = query
    status = await message.reply_text("🔎 正在搜索，请稍候……")
    await run_search(status, query, "all")


async def switch_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    callback = update.callback_query
    if callback is None or callback.message is None:
        return
    await callback.answer()

    mode = (callback.data or "").removeprefix("mode:")
    query = context.user_data.get("last_query", "")
    if mode not in MODE_LABELS or len(query) < 2:
        await callback.message.reply_text("之前的搜索已过期，请重新发送关键词。")
        return

    status = await callback.message.reply_text("🔎 正在搜索，请稍候……")
    await run_search(status, query, mode)


def main() -> None:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit(
            "BOT_TOKEN is not set. Create a bot with @BotFather, then run:\n"
            "  BOT_TOKEN=<your-token> python bot.py"
        )

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", start))
    app.add_handler(CommandHandler("tg", tg_command))
    app.add_handler(CommandHandler("web", web_command))
    app.add_handler(CommandHandler("all", all_command))
    app.add_handler(CommandHandler("find", find_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("myid", myid_command))
    app.add_handler(CommandHandler("chats", chats_command))
    app.add_handler(CommandHandler("send", send_command))
    app.add_handler(ChatMemberHandler(track_membership, ChatMemberHandler.MY_CHAT_MEMBER))
    # Index group/channel messages (needs privacy mode off to see them all).
    app.add_handler(MessageHandler(
        filters.ChatType.GROUPS | filters.ChatType.CHANNEL,
        index_group_message,
    ))
    app.add_handler(CallbackQueryHandler(switch_mode, pattern=r"^mode:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, search))

    logger.info("Bot starting (polling)…")
    # MY_CHAT_MEMBER is not in the default update set; without it the bot
    # would not notice being added to a group until someone speaks there.
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
