"""AI Telegram Search Bot.

Search modes:
- ``all`` (default, 万能搜): Telegram channels/groups + web, merged
- ``telegram``: Telegram resources only
- ``web``: plain web search for anything

Send a keyword for universal search, ``/tg`` / ``/web`` / ``/all`` to pick
a mode, or use the buttons under a result to re-run in another mode.
"""

from __future__ import annotations

import asyncio
import logging
import os

import requests
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from search import format_results, search_web
from summarize import SummarizeError, ai_configured, format_summary, summarize_results

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

WELCOME = (
    "🔍 AI 万能搜已启动\n\n"
    "直接发送关键词：万能搜（Telegram 频道/群组 + 全网一起找）\n"
    "/tg 关键词：只搜 Telegram 资源\n"
    "/web 关键词：只搜全网任意内容\n\n"
    "结果下方有按钮，可以一键切换模式重搜。"
)

MODE_LABELS = {"all": "🔎 万能搜", "telegram": "✈️ Telegram 资源", "web": "🌐 全网"}


def switch_button(mode: str) -> InlineKeyboardMarkup:
    labels = {"all": "🔎 万能搜", "telegram": "✈️ 只搜 Telegram", "web": "🌐 只搜全网"}
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(labels[m], callback_data=f"mode:{m}")
        for m in ("all", "telegram", "web") if m != mode
    ]])


async def run_search(status, query: str, mode: str) -> None:
    """Search and edit ``status`` message with the outcome."""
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

    if not results:
        await status.edit_text(
            f"在{MODE_LABELS[mode]}里暂时没有找到结果，换个关键词或切换模式试试。",
            reply_markup=switch_button(mode),
        )
        return

    shown_query = query if len(query) <= 50 else query[:50] + "…"
    header = f"{MODE_LABELS[mode]} · {shown_query}\n\n"
    if ai_configured():
        try:
            summary = await asyncio.to_thread(summarize_results, query, results)
            await status.edit_text(
                header + format_summary(summary, results),
                reply_markup=switch_button(mode),
            )
            return
        except SummarizeError:
            logger.exception("AI summarisation failed; falling back to plain results")

    await status.edit_text(
        header + format_results(results), reply_markup=switch_button(mode)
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
        command = {"all": "all", "telegram": "tg", "web": "web"}[mode]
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
    app.add_handler(CallbackQueryHandler(switch_mode, pattern=r"^mode:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, search))

    logger.info("Bot starting (polling)…")
    app.run_polling()


if __name__ == "__main__":
    main()
