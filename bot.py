
import os
import re
import json
import logging
import asyncio
from urllib.parse import urlparse

import phonenumbers
from phonenumbers import geocoder, carrier, number_type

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


def load_circle_data():
    try:
        with open("india_mobile_circle.json", "r", encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        logging.warning("Mobile circle database unavailable.")
        return {}


CIRCLE_DATA = load_circle_data()


def get_mobile_circle(number):
    digits = re.sub(r"\D", "", number)

    if digits.startswith("91"):
        digits = digits[2:]

    if len(digits) != 10:
        return None

    return CIRCLE_DATA.get(digits[:5])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🛡️ Welcome to CYBER RAKSHA AI!\n\n"
        "AI-powered Cyber Security Assistant.\n\n"
        "Commands:\n"
        "/start - Start bot\n"
        "/help - Help\n"
        "/linkcheck - Check URL format\n"
        "/mobile - Mobile number information"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🛡️ CYBER RAKSHA HELP\n\n"
        "/start - Start bot\n"
        "/help - Show help\n"
        "/linkcheck URL - Basic URL check\n"
        "/mobile NUMBER - Mobile number information\n\n"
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


async def mobile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "उदाहरण:\n/mobile +919876543210"
        )
        return

    raw_number = context.args[0].strip()

    try:
        phone = phonenumbers.parse(raw_number, "IN")

        if not phonenumbers.is_possible_number(phone):
            await update.message.reply_text("❌ मोबाइल नंबर सही फॉर्मेट में नहीं है।")
            return

        if not phonenumbers.is_valid_number(phone):
            await update.message.reply_text("❌ यह नंबर वैध नंबरिंग फॉर्मेट में नहीं है।")
            return

        country = geocoder.description_for_number(phone, "en") or "उपलब्ध नहीं"
        operator = carrier.name_for_number(phone, "en") or "उपलब्ध नहीं"

        number_types = {
            phonenumbers.PhoneNumberType.MOBILE: "Mobile",
            phonenumbers.PhoneNumberType.FIXED_LINE: "Fixed Line",
            phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE: "Fixed Line / Mobile",
            phonenumbers.PhoneNumberType.TOLL_FREE: "Toll Free",
            phonenumbers.PhoneNumberType.PREMIUM_RATE: "Premium Rate",
            phonenumbers.PhoneNumberType.VOIP: "VoIP",
        }

        phone_type = number_types.get(
            number_type(phone),
            "Other / Unknown"
        )

        circle = get_mobile_circle(raw_number)

        if circle:
            circle_text = (
                f"State: {circle.get('state', 'उपलब्ध नहीं')}\n"
                f"Telecom Circle: {circle.get('circle', 'उपलब्ध नहीं')}"
            )
        else:
            circle_text = (
                "State / Telecom Circle: डेटाबेस में उपलब्ध नहीं"
            )

        result = (
            "📱 MOBILE NUMBER REPORT\n\n"
            f"Number: {phonenumbers.format_number(phone, phonenumbers.PhoneNumberFormat.INTERNATIONAL)}\n"
            f"Country: {phone.country_code}\n"
            f"Numbering Region: {country}\n"
            f"Operator Metadata: {operator}\n"
            f"Number Type: {phone_type}\n\n"
            f"{circle_text}\n\n"
            "⚠️ यह नंबरिंग मेटाडेटा पर आधारित जानकारी है। "
            "MNP के कारण ऑपरेटर या मूल सर्किल की जानकारी पुरानी हो सकती है। "
            "यह वर्तमान लोकेशन, लाइव SIM लोकेशन या व्यक्ति की पहचान नहीं बताता।"
        )

        await update.message.reply_text(result)

    except phonenumbers.NumberParseException:
        await update.message.reply_text(
            "❌ नंबर समझ नहीं आया। उदाहरण: /mobile +919876543210"
        )
    except Exception:
        logging.exception("Mobile lookup error")
        await update.message.reply_text(
            "मोबाइल नंबर की जाँच नहीं हो सकी।"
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
            model="openai/gpt-oss-120b",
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
    app.add_handler(CommandHandler("mobile", mobile))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, ask_ai)
    )

    print("CYBER RAKSHA BOT STARTING...")
    app.run_polling()


if __name__ == "__main__":
    main()
