import os
import re
import logging
import asyncio
from urllib.parse import urlparse

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)
from groq import Groq

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🛡️ Welcome to CYBER RAKSHA AI!\n\n"
        "AI-powered Cyber Security Assistant.\n\n"
        "Commands:\n"
        "/start - Start bot\n"
        "/help - Help\n"
        "/linkcheck - Check URL format"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🛡️ CYBER RAKSHA HELP\n\n"
        "/start - Start bot\n"
        "/help - Show help\n"
        "/linkcheck URL - Basic URL check\n\n"
        "Ask cybersecurity questions in any language."
    )


async def linkcheck(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "Example: /linkcheck https://example.com"
        )
        return

    url = context.args[0].strip()
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        await update.message.reply_text("Invalid URL format.")
        return

    await update.message.reply_text(
        f"🔎 URL: {url}\n"
        f"HTTPS: {'Yes' if parsed.scheme == 'https' else 'No'}\n\n"
        "⚠️ This is only a basic format check. "
        "It does not prove that the website is safe."
    )


async def ask_ai(update: Update, context: ContextTypes.DEFAULT_TYPE):
    question = update.message.text

    if not client:
        await update.message.reply_text(
            "⚠️ Groq API key is not configured."
        )
        return

    try:
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Cyber Raksha AI. "
                        "Reply in the user's language. "
                        "Help with safe and lawful cybersecurity questions. "
                        "Never claim access to private telecom or police records."
                    )
                },
                {"role": "user", "content": question}
            ],
            max_tokens=700
        )

        answer = response.choices[0].message.content
        await update.message.reply_text(answer[:4000])

    except Exception:
        logging.exception("Groq API error")
        await update.message.reply_text(
            "AI se jawab lene mein dikkat aa rahi hai."
        )


def main():
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN is missing")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("linkcheck", linkcheck))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, ask_ai)
    )

    print("CYBER RAKSHA BOT STARTING...")
    app.run_polling()


if __name__ == "__main__":
    main()
