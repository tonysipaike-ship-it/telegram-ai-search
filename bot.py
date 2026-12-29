"""AI Telegram Search Bot.

Send a keyword and the bot searches public web pages for Telegram
resources, replying with the top results.
"""

from __future__ import annotations

import asyncio
import logging
import os

import requests
from telegram import Update
from telegram.ext import (
    Application,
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
    "发送关键词即可搜索公开网页及 Telegram 资源。"
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_message is not None:
        await update.effective_message.reply_text(WELCOME)


async def search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or not message.text:
        return

    query = message.text.strip()
    if len(query) < 2:
        await message.reply_text("关键词太短了，至少输入 2 个字符试试。")
        return

    status = await message.reply_text("🔎 正在搜索，请稍候……")

    try:
        # search_web does blocking HTTP; keep the event loop free so other
        # users' messages are still handled while this search runs.
        results = await asyncio.to_thread(search_web, query)
    except requests.RequestException:
        logger.exception("Search request failed for query %r", query)
        await status.edit_text("搜索服务暂时不可用，请稍后再试。")
        return
    except Exception:
        logger.exception("Unexpected error while searching for %r", query)
        await status.edit_text("搜索时出了点问题，请换个关键词再试。")
        return

    if not results:
        await status.edit_text("暂时没有找到结果，请换个关键词试试。")
        return

    if ai_configured():
        try:
            summary = await asyncio.to_thread(summarize_results, query, results)
            await status.edit_text(format_summary(summary, results))
            return
        except SummarizeError:
            logger.exception("AI summarisation failed; falling back to plain results")

    await status.edit_text(format_results(results))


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
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, search))

    logger.info("Bot starting (polling)…")
    app.run_polling()


if __name__ == "__main__":
    main()
