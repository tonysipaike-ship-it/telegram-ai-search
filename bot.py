"""AI Telegram Search Bot.

Two search modes:
- ``telegram`` (default): bias results toward Telegram channels/groups
- ``web``: plain web search for anything

Send a keyword for Telegram mode, ``/web <keyword>`` for web mode, or use
the button under a result to re-run the same query in the other mode.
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
    "🔍 AI 极搜助手已启动\n\n"
    "直接发送关键词：搜索 Telegram 频道/群组资源\n"
    "/web 关键词：搜索全网任意内容\n"
    "/tg 关键词：同直接发送\n\n"
    "结果下方有按钮，可以一键切换模式重搜。"
)

MODE_LABELS = {"telegram": "✈️ Telegram 资源", "web": "🌐 全网"}


def switch_button(mode: str) -> InlineKeyboardMarkup:
    other = "web" if mode == "telegram" else "telegram"
    label = "🌐 改搜全网" if other == "web" else "✈️ 改搜 Telegram"
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(label, callback_data=f"mode:{other}")]]
    )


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
        await message.reply_text(
            f"用法：/{'web' if mode == 'web' else 'tg'} 关键词（至少 2 个字符）"
        )
        return
    context.user_data["last_query"] = query
    status = await message.reply_text("🔎 正在搜索，请稍候……")
    await run_search(status, query, mode)


async def tg_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await search_command(update, context, "telegram")


async def web_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await search_command(update, context, "web")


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
    await run_search(status, query, "telegram")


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
    app.add_handler(CallbackQueryHandler(switch_mode, pattern=r"^mode:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, search))

    logger.info("Bot starting (polling)…")
    app.run_polling()


if __name__ == "__main__":
    main()
