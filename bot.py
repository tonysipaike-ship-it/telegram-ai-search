import os
import requests
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

TOKEN = os.getenv("BOT_TOKEN")
SEARCH_API = "https://html.duckduckgo.com/html/"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🔍 AI 极搜助手已启动\n\n"
        "发送关键词即可搜索公开网页及 Telegram 资源。"
    )

def search_web(query):
    try:
        r = requests.get(
            SEARCH_API,
            params={"q": query + " Telegram"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=15
        )
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(r.text, "html.parser")
        results = []

        for item in soup.select(".result")[:8]:
            title = item.select_one(".result__title")
            link = item.select_one(".result__url")
            snippet = item.select_one(".result__snippet")

            if title and link:
                results.append(
                    f"🔹 {title.get_text(' ', strip=True)}\n"
                    f"{link.get_text(' ', strip=True)}\n"
                    f"{snippet.get_text(' ', strip=True) if snippet else ''}"
                )

        return results
    except Exception:
        return []

async def search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.message.text.strip()

    if len(query) < 2:
        return

    msg = await update.message.reply_text("🔎 正在搜索，请稍候……")

    results = search_web(query)

    if not results:
        await msg.edit_text("暂时没有找到结果，请换个关键词试试。")
        return

    text = "\n\n".join(results)
    await msg.edit_text(text[:4000])

def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, search))

    app.run_polling()

if __name__ == "__main__":
    main()
