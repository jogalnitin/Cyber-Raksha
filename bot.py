
import os
import re
import json
import logging
from pathlib import Path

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


# ==========================================
# CONFIGURATION
# ==========================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

BASE_DIR = Path(__file__).resolve().parent

CIRCLE_DATABASE = BASE_DIR / "india_mobile_circle.json"

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

logger = logging.getLogger("CYBER_RAKSHA_AI")


# ==========================================
# MOBILE CIRCLE DATABASE
# ==========================================

def load_circle_data():

    try:
        if not CIRCLE_DATABASE.exists():
            return {}

        with open(
            CIRCLE_DATABASE,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        if not isinstance(data, dict):
            return {}

        clean_data = {}

        for prefix, details in data.items():

            if not isinstance(prefix, str):
                continue

            if not re.fullmatch(r"\d{5}", prefix):
                continue

            if not isinstance(details, dict):
                continue

            clean_data[prefix] = {
                "state": str(
                    details.get("state", "Unavailable")
                )[:100],

                "circle": str(
                    details.get("circle", "Unavailable")
                )[:100]
            }

        logger.info(
            "Circle database loaded: %s records",
            len(clean_data)
        )

        return clean_data

    except Exception:
        logger.exception("Database loading error")
        return {}


CIRCLE_DATA = load_circle_data()


# ==========================================
# CIRCLE LOOKUP
# ==========================================

def get_mobile_circle(phone):

    try:

        if phone.country_code != 91:
            return None

        digits = str(phone.national_number)

        if len(digits) != 10:
            return None

        return CIRCLE_DATA.get(digits[:5])

    except Exception:
        return None


# ==========================================
# NUMBER TYPE
# ==========================================

def get_number_type(phone):

    types = {

        phonenumbers.PhoneNumberType.MOBILE:
            "Mobile",

        phonenumbers.PhoneNumberType.FIXED_LINE:
            "Fixed Line",

        phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE:
            "Fixed Line / Mobile",

        phonenumbers.PhoneNumberType.TOLL_FREE:
            "Toll Free",

        phonenumbers.PhoneNumberType.PREMIUM_RATE:
            "Premium Rate",

        phonenumbers.PhoneNumberType.VOIP:
            "VoIP",

        phonenumbers.PhoneNumberType.SHARED_COST:
            "Shared Cost",

        phonenumbers.PhoneNumberType.PAGER:
            "Pager",

        phonenumbers.PhoneNumberType.UAN:
            "UAN",

        phonenumbers.PhoneNumberType.VOICEMAIL:
            "Voicemail",

        phonenumbers.PhoneNumberType.UNKNOWN:
            "Unknown"
    }

    return types.get(
        number_type(phone),
        "Unknown"
    )


# ==========================================
# MOBILE NUMBER INFORMATION
# ==========================================

def mobile_lookup(raw_number):

    raw_number = raw_number.strip()

    # Parse number
    phone = phonenumbers.parse(
        raw_number,
        "IN"
    )

    # Validate number
    if not phonenumbers.is_possible_number(phone):
        return None

    if not phonenumbers.is_valid_number(phone):
        return None

    # Basic information
    formatted_number = phonenumbers.format_number(
        phone,
        phonenumbers.PhoneNumberFormat.INTERNATIONAL
    )

    country_code = f"+{phone.country_code}"

    region = (
        geocoder.description_for_number(
            phone,
            "en"
        ) or "Unavailable"
    )

    operator = (
        carrier.name_for_number(
            phone,
            "en"
        ) or "Unavailable"
    )

    phone_type = get_number_type(phone)

    # Circle information
    circle = get_mobile_circle(phone)

    if circle:

        state = circle.get(
            "state",
            "Unavailable"
        )

        telecom_circle = circle.get(
            "circle",
            "Unavailable"
        )

    else:

        state = "Unavailable"
        telecom_circle = "Unavailable"

    # Final report
    result = (
        "📱 MOBILE NUMBER INFORMATION\n"
        "━━━━━━━━━━━━━━━━━━\n\n"

        f"📞 Number: {formatted_number}\n"
        f"🌍 Country Code: {country_code}\n"
        f"🗺️ Region: {region}\n"
        f"📡 Operator: {operator}\n"
        f"📋 Number Type: {phone_type}\n\n"

        "━━━━━━━━━━━━━━━━━━\n"
        "📍 TELECOM CIRCLE\n"
        "━━━━━━━━━━━━━━━━━━\n\n"

        f"State: {state}\n"
        f"Circle: {telecom_circle}\n"
    )

    return result


# ==========================================
# START COMMAND
# ==========================================

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    await update.effective_message.reply_text(
        "🛡️ CYBER RAKSHA AI\n\n"
        "📱 Mobile Number Information System\n\n"
        "मोबाइल नंबर भेजकर जानकारी प्राप्त करें।\n\n"
        "Example:\n"
        "+919876543210\n\n"
        "या इस्तेमाल करें:\n"
        "/mobile +919876543210"
    )


# ==========================================
# HELP COMMAND
# ==========================================

async def help_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    await update.effective_message.reply_text(
        "📱 MOBILE NUMBER SEARCH\n\n"
        "नंबर भेजें और जानकारी प्राप्त करें।\n\n"
        "Example:\n"
        "/mobile +919876543210"
    )


# ==========================================
# MOBILE COMMAND
# ==========================================

async def mobile(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not context.args:

        await update.effective_message.reply_text(
            "मोबाइल नंबर भेजें।\n"
            "Example: /mobile +919876543210"
        )

        return

    raw_number = " ".join(context.args)

    await process_mobile(
        update,
        raw_number
    )


# ==========================================
# PROCESS MOBILE NUMBER
# ==========================================

async def process_mobile(
    update: Update,
    raw_number: str
):

    message = update.effective_message

    try:

        result = mobile_lookup(raw_number)

        if not result:

            await message.reply_text(
                "❌ Invalid Mobile Number"
            )

            return

        await message.reply_text(
            result
        )

    except phonenumbers.NumberParseException:

        await message.reply_text(
            "❌ Invalid Mobile Number"
        )

    except Exception:

        logger.exception(
            "Mobile lookup failed"
        )

        await message.reply_text(
            "❌ Search Failed"
        )


# ==========================================
# DIRECT NUMBER SEARCH
# ==========================================

async def text_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    message = update.effective_message

    if not message or not message.text:
        return

    raw_number = message.text.strip()

    # Only process number-like messages
    if not re.fullmatch(
        r"[+0-9\s().-]{7,25}",
        raw_number
    ):
        return

    await process_mobile(
        update,
        raw_number
    )


# ==========================================
# ERROR HANDLER
# ==========================================

async def error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE
):

    logger.error(
        "Bot error: %s",
        context.error,
        exc_info=context.error
    )


# ==========================================
# MAIN
# ==========================================

def main():

    if not BOT_TOKEN:
        raise ValueError(
            "BOT_TOKEN environment variable missing!"
        )

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .build()
    )

    # Commands
    app.add_handler(
        CommandHandler("start", start)
    )

    app.add_handler(
        CommandHandler("help", help_command)
    )

    app.add_handler(
        CommandHandler("mobile", mobile)
    )

    # Direct mobile number search
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            text_handler
        )
    )

    app.add_error_handler(
        error_handler
    )

    print("================================")
    print("🛡️ CYBER RAKSHA AI")
    print("📱 MOBILE INFORMATION SYSTEM")
    print("🚀 BOT STARTED")
    print("================================")

    app.run_polling(
        drop_pending_updates=True,
        allowed_updates=Update.ALL_TYPES
    )


# ==========================================
# RUN
# ==========================================

if __name__ == "__main__":
    main()
