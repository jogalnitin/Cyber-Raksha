
import os
import re
import json
import time
import logging
import asyncio
import ipaddress

from pathlib import Path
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

from groq import (
    Groq,
    APIConnectionError,
    APIStatusError,
    AuthenticationError,
    RateLimitError
)


# ==========================================
# LOGGING CONFIGURATION
# ==========================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

logger = logging.getLogger("CYBER_RAKSHA_AI")


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

GROQ_MODEL = "openai/gpt-oss-120b"

MESSAGE_LIMIT = 3900
AI_INPUT_LIMIT = 6000
AI_MAX_TOKENS = 900
AI_COOLDOWN = 3

HTTP_TIMEOUT = 45

CIRCLE_DATABASE = BASE_DIR / "india_mobile_circle.json"

client = None

if GROQ_API_KEY:
    client = Groq(
        api_key=GROQ_API_KEY,
        timeout=HTTP_TIMEOUT,
        max_retries=2
    )


# ==========================================
# MOBILE CIRCLE DATABASE
# ==========================================

def load_circle_data():

    try:
        if not CIRCLE_DATABASE.exists():
            logger.warning("Mobile circle database not found.")
            return {}

        with open(
            CIRCLE_DATABASE,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        if not isinstance(data, dict):
            logger.warning("Invalid circle database format.")
            return {}

        return data

    except json.JSONDecodeError:
        logger.exception("Invalid JSON in circle database.")
        return {}

    except OSError:
        logger.exception("Unable to read circle database.")
        return {}

    except Exception:
        logger.exception("Circle database error.")
        return {}


CIRCLE_DATA = load_circle_data()


def get_mobile_circle(phone):

    try:

        if phone.country_code != 91:
            return None

        digits = str(phone.national_number)

        if len(digits) != 10:
            return None

        circle = CIRCLE_DATA.get(digits[:5])

        if isinstance(circle, dict):
            return circle

        return None

    except Exception:
        logger.exception("Mobile circle lookup error.")
        return None


# ==========================================
# MESSAGE SPLITTER
# ==========================================

def split_message(text, limit=MESSAGE_LIMIT):

    if not text:
        return ["कोई जानकारी उपलब्ध नहीं।"]

    chunks = []

    while len(text) > limit:

        split_at = text.rfind("\n", 0, limit)

        if split_at <= 0:
            split_at = text.rfind(" ", 0, limit)

        if split_at <= 0:
            split_at = limit

        chunks.append(text[:split_at].strip())

        text = text[split_at:].lstrip()

    if text:
        chunks.append(text)

    return chunks


async def send_long(update, text):

    message = update.effective_message

    if not message:
        return

    for chunk in split_message(text):
        await message.reply_text(chunk)


# ==========================================
# URL VALIDATION
# ==========================================

def validate_hostname(hostname):

    if not hostname:
        return False

    if len(hostname) > 253:
        return False

    # Check IP address
    try:
        ipaddress.ip_address(hostname)
        return True

    except ValueError:
        pass

    # Check domain name
    try:
        ascii_hostname = hostname.encode("idna").decode("ascii")

    except UnicodeError:
        return False

    ascii_hostname = ascii_hostname.rstrip(".")

    if not ascii_hostname or len(ascii_hostname) > 253:
        return False

    labels = ascii_hostname.split(".")

    for label in labels:

        if not label or len(label) > 63:
            return False

        if not re.fullmatch(
            r"[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?",
            label
        ):
            return False

    return True


# ==========================================
# START COMMAND
# ==========================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.effective_message.reply_text(

        "🛡️ Welcome to CYBER RAKSHA AI!\n\n"

        "AI-powered Cyber Security Assistant.\n\n"

        "Available Commands:\n\n"

        "/start - Start bot\n"
        "/help - Help\n"
        "/linkcheck - Check URL format\n"
        "/mobile - Mobile number information\n\n"

        "आप मुझसे Cyber Security से जुड़े सवाल भी पूछ सकते हैं।"

    )


# ==========================================
# HELP COMMAND
# ==========================================

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.effective_message.reply_text(

        "🛡️ CYBER RAKSHA AI HELP\n\n"

        "/start - Start bot\n"
        "/help - Show help\n"
        "/linkcheck URL - Basic URL check\n"
        "/mobile NUMBER - Mobile number information\n\n"

        "आप Cyber Security, Python Programming, "
        "Networking और Defensive Security के सवाल पूछ सकते हैं।\n\n"

        "⚠️ केवल कानूनी और सुरक्षित Cyber Security गतिविधियों के लिए उपयोग करें।"

    )


# ==========================================
# URL CHECK COMMAND
# ==========================================

async def linkcheck(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not context.args:

        await update.effective_message.reply_text(

            "🔎 URL Check Example:\n\n"
            "/linkcheck https://example.com"

        )

        return

    url = context.args[0].strip()

    try:

        if len(url) > 2048:
            raise ValueError("URL too long")

        if any(char.isspace() for char in url):
            raise ValueError("Whitespace in URL")

        parsed = urlparse(url)

        if parsed.scheme.lower() not in ("http", "https"):
            raise ValueError("Invalid URL scheme")

        if not parsed.netloc:
            raise ValueError("Missing network location")

        if not parsed.hostname:
            raise ValueError("Missing hostname")

        if parsed.username or parsed.password:
            raise ValueError("URL credentials not accepted")

        # Validate port
        port = parsed.port

        hostname = parsed.hostname

        if not validate_hostname(hostname):
            raise ValueError("Invalid hostname")

        result = (

            "🔎 URL ANALYSIS REPORT\n\n"

            f"URL: {url}\n"
            f"Hostname: {hostname}\n"
            f"Protocol: {parsed.scheme.upper()}\n"
            f"HTTPS: {'Yes' if parsed.scheme.lower() == 'https' else 'No'}\n"
            f"Port: {port or 'Default'}\n\n"

            "📋 VALIDATION RESULT\n\n"

            "URL format: Valid\n"
            "Hostname format: Valid\n\n"

            "⚠️ SECURITY NOTICE\n\n"

            "यह केवल Basic URL Format Check है।\n\n"

            "यह वेबसाइट को खोलकर जाँच नहीं करता।\n"
            "यह Malware या Phishing की पुष्टि नहीं करता।\n"
            "HTTPS होने का मतलब वेबसाइट पूरी तरह सुरक्षित होना नहीं है।"

        )

        await send_long(update, result)

    except (ValueError, TypeError):

        await update.effective_message.reply_text(

            "❌ Invalid URL format.\n\n"
            "Example:\n"
            "/linkcheck https://example.com"

        )

    except Exception:

        logger.exception("URL check error.")

        await update.effective_message.reply_text(
            "❌ URL की जाँच नहीं हो सकी।"
        )


# ==========================================
# MOBILE NUMBER CHECK
# ==========================================

async def mobile(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not context.args:

        await update.effective_message.reply_text(

            "📱 मोबाइल नंबर जाँचने के लिए:\n\n"
            "/mobile +919876543210"

        )

        return

    raw_number = " ".join(context.args).strip()

    try:

        # Parse phone number
        phone = phonenumbers.parse(raw_number, "IN")

        # Possible number check
        if not phonenumbers.is_possible_number(phone):

            await update.effective_message.reply_text(
                "❌ मोबाइल नंबर सही फॉर्मेट में नहीं है।"
            )

            return

        # Valid number check
        if not phonenumbers.is_valid_number(phone):

            await update.effective_message.reply_text(
                "❌ यह नंबर वैध numbering format में नहीं है।"
            )

            return

        # Country / Region
        country = (
            geocoder.description_for_number(phone, "en")
            or "उपलब्ध नहीं"
        )

        # Operator metadata
        operator = (
            carrier.name_for_number(phone, "en")
            or "उपलब्ध नहीं"
        )

        # Number type mapping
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

            phonenumbers.PhoneNumberType.UNKNOWN: "Unknown"

        }

        phone_type = number_types.get(
            number_type(phone),
            "Other / Unknown"
        )

        # Circle database lookup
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

            "MNP के कारण Operator या Original Telecom Circle की जानकारी पुरानी हो सकती है।\n\n"

            "यह रिपोर्ट वर्तमान लोकेशन, Live SIM Location, "
            "Call Records या व्यक्ति की पहचान नहीं बताती।"

        )

        await send_long(update, result)

    except phonenumbers.NumberParseException:

        await update.effective_message.reply_text(

            "❌ नंबर समझ नहीं आया।\n\n"
            "उदाहरण:\n"
            "/mobile +919876543210"

        )

    except Exception:

        logger.exception("Mobile lookup error.")

        await update.effective_message.reply_text(
            "❌ मोबाइल नंबर की जाँच नहीं हो सकी।"
        )


# ==========================================
# CYBER RAKSHA AI
# ==========================================

SYSTEM_PROMPT = """

You are CYBER RAKSHA AI, a helpful cybersecurity assistant.

LANGUAGE:
- Reply in the user's language.
- Use simple and clear explanations.
- Prefer Hindi when the user speaks Hindi.

CAPABILITIES:
- Cybersecurity education.
- Defensive security.
- Python programming.
- Networking.
- Linux fundamentals.
- Secure coding.
- Authorized penetration testing.
- Vulnerability explanation.
- Security awareness.

SAFETY:
- Help with legal and authorized security testing.
- Do not help with credential theft.
- Do not help deploy malware.
- Do not assist unauthorized access.
- Do not provide instructions for cyber abuse.
- Offer safe defensive alternatives when necessary.

PRIVACY:
- Never claim access to private telecom records.
- Never claim access to police databases.
- Never claim access to private accounts.
- Never claim live SIM tracking.
- Clearly explain limitations.

ACCURACY:
- Do not invent information.
- If uncertain, say so honestly.
- Give step-by-step explanations when useful.

You are CYBER RAKSHA AI.

"""


async def ask_ai(update: Update, context: ContextTypes.DEFAULT_TYPE):

    message = update.effective_message

    if not message:
        return

    question = (message.text or "").strip()

    if not question:
        return

    # Check API configuration
    if not client:

        await message.reply_text(

            "⚠️ Groq API Key configured नहीं है।\n\n"
            "Hosting Environment Variables में GROQ_API_KEY सेट करें।"

        )

        return

    # Input length validation
    if len(question) > AI_INPUT_LIMIT:

        await message.reply_text(

            f"❌ आपका सवाल बहुत लंबा है।\n"
            f"Maximum limit: {AI_INPUT_LIMIT} characters."

        )

        return

    # User rate limiting
    user_id = update.effective_user.id if update.effective_user else 0

    current_time = time.monotonic()

    last_request = context.user_data.get("last_ai_request", 0)

    remaining = AI_COOLDOWN - (current_time - last_request)

    if remaining > 0:

        await message.reply_text(

            f"⏳ कृपया {remaining:.1f} सेकंड बाद दोबारा सवाल पूछें।"

        )

        return

    context.user_data["last_ai_request"] = current_time

    try:

        # Typing status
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
                    "content": SYSTEM_PROMPT
                },

                {
                    "role": "user",
                    "content": question
                }

            ],

            max_tokens=AI_MAX_TOKENS,

            temperature=0.5

        )

        # Extract response safely
        answer = ""

        if response.choices:

            answer = (
                response.choices[0].message.content or ""
            )

        if not answer.strip():

            answer = (
                "AI से कोई जवाब प्राप्त नहीं हुआ। कृपया दोबारा प्रयास करें।"
            )

        # Send long response
        await send_long(update, answer)

    except AuthenticationError:

        logger.exception("Groq authentication error.")

        await message.reply_text(

            "❌ Groq API Key गलत है या स्वीकार नहीं की गई।"

        )

    except RateLimitError:

        logger.warning("Groq rate limit reached.")

        await message.reply_text(

            "⏳ Groq API की Rate Limit पूरी हो गई है। "
            "थोड़ी देर बाद कोशिश करें।"

        )

    except APIConnectionError:

        logger.exception("Groq connection error.")

        await message.reply_text(

            "🌐 Groq API से कनेक्शन नहीं हो पा रहा है। "
            "इंटरनेट या API सेवा की जाँच करें।"

        )

    except APIStatusError as error:

        logger.exception("Groq API status error.")

        await message.reply_text(

            f"❌ Groq API Error: HTTP {error.status_code}\n"
            "कृपया बाद में दोबारा प्रयास करें।"

        )

    except Exception:

        logger.exception("Unexpected AI error.")

        await message.reply_text(

            "❌ AI से जवाब लेने में समस्या आ रही है।\n"
            "कृपया थोड़ी देर बाद दोबारा कोशिश करें।"

        )


# ==========================================
# ERROR HANDLER
# ==========================================

async def error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE
):

    error = context.error

    if error:

        logger.error(

            "Telegram bot error: %s",
            error,
            exc_info=(
                type(error),
                error,
                error.__traceback__
            )

        )

    else:

        logger.error("Unknown Telegram bot error.")


# ==========================================
# MAIN FUNCTION
# ==========================================

def main():

    global client

    if not BOT_TOKEN:

        raise ValueError(
            "BOT_TOKEN environment variable missing!"
        )

    if not GROQ_API_KEY:

        logger.warning(
            "GROQ_API_KEY missing. AI functionality will be disabled."
        )

    print("===================================")
    print("🛡️ CYBER RAKSHA AI")
    print("🚀 BOT STARTING...")
    print("===================================")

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

    # Start polling
    app.run_polling(

        drop_pending_updates=True,

        allowed_updates=Update.ALL_TYPES

    )


# ==========================================
# RUN BOT
# ==========================================

if __name__ == "__main__":

    main()
