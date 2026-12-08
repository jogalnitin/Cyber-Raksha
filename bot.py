
import os
import re
import json
import logging
import asyncio
from urllib.parse import urlparse

import phonenumbers
from phonenumbers import geocoder, carrier, number_type

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

from groq import Groq


# ==============================
# LOGGING CONFIGURATION
# ==============================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

logger = logging.getLogger(__name__)


# ==============================
# CONFIGURATION
# ==============================

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

GROQ_MODEL = "openai/gpt-oss-120b"

MESSAGE_LIMIT = 4000

client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None


# ==============================
# MOBILE CIRCLE DATABASE
# ==============================

def load_circle_data():
    try:
        with open(
            "india_mobile_circle.json",
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

            if isinstance(data, dict):
                return data

            logger.warning("Invalid mobile circle database format.")
            return {}

    except (FileNotFoundError, json.JSONDecodeError, OSError):
        logger.warning("Mobile circle database unavailable.")
        return {}

    except Exception:
        logger.exception("Circle database loading error.")
        return {}


CIRCLE_DATA = load_circle_data()


def get_mobile_circle(phone):

    try:
        if phone.country_code != 91:
            return None

        digits = str(phone.national_number)

        if len(digits) != 10:
            return None

        return CIRCLE_DATA.get(digits[:5])

    except Exception:
        logger.exception("Mobile circle lookup error.")
        return None


# ==============================
# MESSAGE SPLITTER
# ==============================

def split_message(text, limit=MESSAGE_LIMIT):

    if not text:
        return ["कोई जानकारी उपलब्ध नहीं।"]

    chunks = []

    while len(text) > limit:

        split_at = text.rfind("\n", 0, limit)

        if split_at <= 0:
            split_at = limit

        chunks.append(text[:split_at])

        text = text[split_at:].lstrip()

    if text:
        chunks.append(text)

    return chunks


async def send_long(update, text):

    for chunk in split_message(text):
        await update.message.reply_text(chunk)


# ==============================
# START COMMAND
# ==============================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_text(
        "🛡️ Welcome to CYBER RAKSHA AI!\n\n"

        "AI-powered Cyber Security Assistant.\n\n"

        "Commands:\n"
        "/start - Start bot\n"
        "/help - Help\n"
        "/linkcheck - Check URL format\n"
        "/mobile - Mobile number information\n\n"

        "आप मुझसे Cyber Security से जुड़े सवाल भी पूछ सकते हैं।"
    )


# ==============================
# HELP COMMAND
# ==============================

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_text(
        "🛡️ CYBER RAKSHA HELP\n\n"

        "/start - Start bot\n"
        "/help - Show help\n"
        "/linkcheck URL - Basic URL check\n"
        "/mobile NUMBER - Mobile number information\n\n"

        "Ask cybersecurity questions in any language.\n\n"

        "⚠️ केवल कानूनी और सुरक्षित Cyber Security गतिविधियों के लिए उपयोग करें।"
    )


# ==============================
# URL CHECK
# ==============================

async def linkcheck(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not context.args:

        await update.message.reply_text(
            "Example:\n"
            "/linkcheck https://example.com"
        )

        return

    url = context.args[0].strip()

    try:

        if any(char.isspace() for char in url):
            raise ValueError("Whitespace in URL")

        parsed = urlparse(url)

        if parsed.scheme.lower() not in ("http", "https"):
            raise ValueError("Invalid scheme")

        if not parsed.hostname:
            raise ValueError("Missing hostname")

        if parsed.username or parsed.password:
            raise ValueError("URL credentials are not accepted")

        # Validate port if supplied
        _ = parsed.port

        hostname = parsed.hostname

        if len(hostname) > 253:
            raise ValueError("Hostname too long")

        result = (
            "🔎 URL ANALYSIS REPORT\n\n"

            f"URL: {url}\n"
            f"Hostname: {hostname}\n"
            f"Protocol: {parsed.scheme.upper()}\n"
            f"HTTPS: {'Yes' if parsed.scheme.lower() == 'https' else 'No'}\n"
            f"Port: {parsed.port or 'Default'}\n\n"

            "⚠️ यह केवल basic URL format check है।\n"
            "यह वेबसाइट की सुरक्षा या विश्वसनीयता की पुष्टि नहीं करता।"
        )

        await send_long(update, result)

    except (ValueError, TypeError):

        await update.message.reply_text(
            "❌ Invalid URL format.\n\n"
            "Example:\n"
            "/linkcheck https://example.com"
        )

    except Exception:

        logger.exception("URL check error")

        await update.message.reply_text(
            "❌ URL की जाँच नहीं हो सकी।"
        )


# ==============================
# MOBILE NUMBER CHECK
# ==============================

async def mobile(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not context.args:

        await update.message.reply_text(
            "📱 मोबाइल नंबर जाँचने के लिए:\n\n"
            "/mobile +919876543210"
        )

        return

    raw_number = context.args[0].strip()

    try:

        phone = phonenumbers.parse(raw_number, "IN")

        # Possible number validation
        if not phonenumbers.is_possible_number(phone):

            await update.message.reply_text(
                "❌ मोबाइल नंबर सही फॉर्मेट में नहीं है।"
            )

            return

        # Valid number validation
        if not phonenumbers.is_valid_number(phone):

            await update.message.reply_text(
                "❌ यह नंबर वैध नंबरिंग फॉर्मेट में नहीं है।"
            )

            return

        # Country information
        country = (
            geocoder.description_for_number(phone, "en")
            or "उपलब्ध नहीं"
        )

        # Operator metadata
        operator = (
            carrier.name_for_number(phone, "en")
            or "उपलब्ध नहीं"
        )

        # Number type
        number_types = {

            phonenumbers.PhoneNumberType.MOBILE: "Mobile",

            phonenumbers.PhoneNumberType.FIXED_LINE: "Fixed Line",

            phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE:
                "Fixed Line / Mobile",

            phonenumbers.PhoneNumberType.TOLL_FREE: "Toll Free",

            phonenumbers.PhoneNumberType.PREMIUM_RATE: "Premium Rate",

            phonenumbers.PhoneNumberType.VOIP: "VoIP",

            phonenumbers.PhoneNumberType.SHARED_COST: "Shared Cost",

            phonenumbers.PhoneNumberType.PAGER: "Pager",

            phonenumbers.PhoneNumberType.UAN: "UAN",

            phonenumbers.PhoneNumberType.VOICEMAIL: "Voicemail",
        }

        phone_type = number_types.get(
            number_type(phone),
            "Other / Unknown"
        )

        # Circle lookup
        circle = get_mobile_circle(phone)

        if isinstance(circle, dict):

            circle_text = (
                f"State: {circle.get('state', 'उपलब्ध नहीं')}\n"
                f"Telecom Circle: {circle.get('circle', 'उपलब्ध नहीं')}"
            )

        else:

            circle_text = (
                "State / Telecom Circle: डेटाबेस में उपलब्ध नहीं"
            )

        # Final report
        result = (

            "📱 MOBILE NUMBER REPORT\n\n"

            f"Number: {phonenumbers.format_number(phone, phonenumbers.PhoneNumberFormat.INTERNATIONAL)}\n"

            f"Country Code: +{phone.country_code}\n"

            f"Numbering Region: {country}\n"

            f"Operator Metadata: {operator}\n"

            f"Number Type: {phone_type}\n\n"

            f"{circle_text}\n\n"

            "⚠️ IMPORTANT INFORMATION\n\n"

            "यह जानकारी सार्वजनिक numbering metadata पर आधारित है।\n\n"

            "MNP के कारण operator या original telecom circle की जानकारी पुरानी हो सकती है।\n\n"

            "यह रिपोर्ट वर्तमान लोकेशन, Live SIM Location, "
            "कॉल रिकॉर्ड या व्यक्ति की पहचान नहीं बताती।"
        )

        await send_long(update, result)

    except phonenumbers.NumberParseException:

        await update.message.reply_text(
            "❌ नंबर समझ नहीं आया।\n\n"
            "उदाहरण:\n"
            "/mobile +919876543210"
        )

    except Exception:

        logger.exception("Mobile lookup error")

        await update.message.reply_text(
            "❌ मोबाइल नंबर की जाँच नहीं हो सकी।"
        )


# ==============================
# CYBER RAKSHA AI
# ==============================

async def ask_ai(update: Update, context: ContextTypes.DEFAULT_TYPE):

    question = (update.message.text or "").strip()

    if not question:
        return

    if not client:

        await update.message.reply_text(
            "⚠️ Groq API key configured नहीं है।"
        )

        return

    try:

        # Show typing status
        await context.bot.send_chat_action(
            chat_id=update.effective_chat.id,
            action=ChatAction.TYPING
        )

        # Groq API request
        response = await asyncio.to_thread(

            client.chat.completions.create,

            model=GROQ_MODEL,

            messages=[

                {
                    "role": "system",

                    "content": (

                        "You are CYBER RAKSHA AI, "
                        "a helpful cybersecurity assistant.\n\n"

                        "Reply in the user's language.\n"

                        "Provide clear, accurate and useful answers.\n"

                        "Help with safe and lawful cybersecurity questions.\n"

                        "Support defensive security, education, "
                        "programming and authorized penetration testing.\n"

                        "Never assist with unauthorized access, "
                        "credential theft, malware deployment or cyber abuse.\n"

                        "Never claim access to private telecom records, "
                        "police databases, private accounts or live SIM locations.\n"

                        "If information is unavailable, say so honestly."
                    )
                },

                {
                    "role": "user",
                    "content": question
                }

            ],

            max_tokens=700
        )

        # Extract AI response
        answer = response.choices[0].message.content

        if not answer or not answer.strip():

            answer = "AI से कोई जवाब प्राप्त नहीं हुआ। दोबारा प्रयास करें।"

        # Send complete response
        await send_long(update, answer)

    except Exception:

        logger.exception("Groq API error")

        await update.message.reply_text(
            "❌ AI से जवाब लेने में समस्या आ रही है।\n"
            "कृपया थोड़ी देर बाद दोबारा कोशिश करें।"
        )


# ==============================
# ERROR HANDLER
# ==============================

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):

    logger.error(
        "Telegram bot error",
        exc_info=context.error
    )


# ==============================
# MAIN FUNCTION
# ==============================

def main():

    if not BOT_TOKEN:

        raise ValueError(
            "❌ BOT_TOKEN environment variable missing!"
        )

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .build()
    )

    # Command handlers
    app.add_handler(
        CommandHandler("start", start)
    )

    app.add_handler(
        CommandHandler("help", help_command)
    )

    app.add_handler(
        CommandHandler("linkcheck", linkcheck)
    )

    app.add_handler(
        CommandHandler("mobile", mobile)
    )

    # AI message handler
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            ask_ai
        )
    )

    # Error handler
    app.add_error_handler(error_handler)

    print("===================================")
    print("🛡️ CYBER RAKSHA AI")
    print("🚀 BOT STARTING...")
    print("===================================")

    app.run_polling(
        drop_pending_updates=True
    )


# ==============================
# RUN BOT
# ==============================

if __name__ == "__main__":
    main()
