
import os
import re
import json
import base64
import logging
import asyncio
from pathlib import Path

import requests
import phonenumbers
from phonenumbers import geocoder, carrier, number_type
from requests.auth import HTTPBasicAuth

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

ZENDESK_SUBDOMAIN = os.getenv(
    "ZENDESK_SUBDOMAIN", ""
).strip()

ZENDESK_EMAIL = os.getenv(
    "ZENDESK_EMAIL", ""
).strip()

ZENDESK_API_TOKEN = os.getenv(
    "ZENDESK_API_TOKEN", ""
).strip()

BASE_DIR = Path(__file__).resolve().parent

CIRCLE_DATABASE = BASE_DIR / "india_mobile_circle.json"

# GitHub Private Database Configuration

GITHUB_TOKEN = os.getenv(
    "GITHUB_TOKEN", ""
).strip()

GITHUB_OWNER = os.getenv(
    "GITHUB_OWNER", ""
).strip()

GITHUB_REPO = os.getenv(
    "GITHUB_REPO",
    "Cyber-Raksha-Private-Data"
).strip()

GITHUB_BRANCH = os.getenv(
    "GITHUB_BRANCH", "main"
).strip()

GITHUB_FILE = os.getenv(
    "GITHUB_FILE", "mobile_data.json"
).strip()

AUTHORIZED_IDS = {
    int(x.strip())
    for x in os.getenv(
        "AUTHORIZED_IDS", ""
    ).split(",")
    if x.strip().isdigit()
}

MOBILE_DATABASE_CACHE = None

ZENDESK_BASE_URL = (
    f"https://{ZENDESK_SUBDOMAIN}.zendesk.com"
    "/api/v2/channels/voice/phone_numbers"
    if ZENDESK_SUBDOMAIN else ""
)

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
# GITHUB PRIVATE MOBILE DATABASE
# ==========================================

def load_github_mobile_database():

    if not all([
        GITHUB_TOKEN,
        GITHUB_OWNER,
        GITHUB_REPO
    ]):
        raise RuntimeError(
            "GitHub configuration missing"
        )

    url = (
        f"https://api.github.com/repos/"
        f"{GITHUB_OWNER}/{GITHUB_REPO}/contents/"
        f"{GITHUB_FILE}"
    )

    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }

    response = requests.get(
        url,
        headers=headers,
        params={"ref": GITHUB_BRANCH},
        timeout=30
    )

    response.raise_for_status()

    file_info = response.json()

    if file_info.get("size", 0) > 1_000_000:
        raise ValueError("Database file is too large")

    if file_info.get("encoding") != "base64":
        raise ValueError("Unsupported database encoding")

    raw_data = base64.b64decode(
        file_info["content"]
    ).decode("utf-8")

    records = json.loads(raw_data)

    if not isinstance(records, list):
        raise ValueError("Invalid database format")

    database = {}

    for item in records:

        if not isinstance(item, dict):
            continue

        number = str(
            item.get("number", "")
        ).strip()

        name = str(
            item.get("name", "")
        ).strip()

        if not re.fullmatch(r"\d{10}", number):
            continue

        if not name or len(name) > 100:
            continue

        database[number] = name

    logger.info(
        "Private mobile database loaded: %s records",
        len(database)
    )

    return database


def get_github_mobile_database():

    global MOBILE_DATABASE_CACHE

    if MOBILE_DATABASE_CACHE is None:

        MOBILE_DATABASE_CACHE = (
            load_github_mobile_database()
        )

    return MOBILE_DATABASE_CACHE


# ==========================================
# AUTHORIZED MOBILE RECORD SEARCH
# ==========================================

async def mobile_record(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    message = update.effective_message
    user = update.effective_user

    if not user or user.id not in AUTHORIZED_IDS:

        await message.reply_text(
            "❌ इस डेटाबेस को देखने की अनुमति नहीं है।"
        )

        return

    if update.effective_chat.type != "private":

        await message.reply_text(
            "कृपया यह कमांड Bot की Private Chat में इस्तेमाल करें।"
        )

        return

    if not context.args:

        await message.reply_text(
            "उपयोग:\n"
            "/record 9876543210"
        )

        return

    number = "".join(context.args)

    if not re.fullmatch(r"\d{10}", number):

        await message.reply_text(
            "❌ कृपया 10 अंकों का मोबाइल नंबर डालें।"
        )

        return

    try:

        database = await asyncio.to_thread(
            get_github_mobile_database
        )

        name = database.get(number)

        if name:

            await message.reply_text(
                "📱 PRIVATE MOBILE RECORD\n"
                "━━━━━━━━━━━━━━━━━━\n\n"
                f"नाम: {name}\n"
                f"मोबाइल: {number}\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "डेटा: Authorized Database"
            )

        else:

            await message.reply_text(
                "❌ इस नंबर का रिकॉर्ड उपलब्ध नहीं है।"
            )

    except Exception:

        logger.exception(
            "Private mobile database lookup failed"
        )

        await message.reply_text(
            "❌ Private Database उपलब्ध नहीं है।"
        )


# ==========================================
# RELOAD PRIVATE DATABASE
# ==========================================

async def reload_mobile_database(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    global MOBILE_DATABASE_CACHE

    user = update.effective_user
    message = update.effective_message

    if not user or user.id not in AUTHORIZED_IDS:

        await message.reply_text(
            "❌ आपको अनुमति नहीं है।"
        )

        return

    if update.effective_chat.type != "private":

        await message.reply_text(
            "यह कमांड केवल Private Chat में इस्तेमाल करें।"
        )

        return

    try:

        database = await asyncio.to_thread(
            load_github_mobile_database
        )

        MOBILE_DATABASE_CACHE = database

        await message.reply_text(
            "✅ GitHub Database Reload Successful\n"
            f"Records Loaded: {len(database)}"
        )

    except Exception:

        logger.exception(
            "Database reload failed"
        )

        await message.reply_text(
            "❌ Database Reload Failed"
        )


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

    phone = phonenumbers.parse(
        raw_number,
        "IN"
    )

    if not phonenumbers.is_possible_number(phone):
        return None

    if not phonenumbers.is_valid_number(phone):
        return None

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
# ZENDESK API REQUEST
# ==========================================

def zendesk_request(
    method,
    endpoint="",
    params=None,
    payload=None
):

    if not all([
        ZENDESK_SUBDOMAIN,
        ZENDESK_EMAIL,
        ZENDESK_API_TOKEN
    ]):

        return {
            "success": False,
            "error": "Zendesk credentials not configured."
        }

    url = ZENDESK_BASE_URL + endpoint

    try:

        response = requests.request(
            method=method,
            url=url,
            params=params,
            json=payload,
            auth=HTTPBasicAuth(
                f"{ZENDESK_EMAIL}/token",
                ZENDESK_API_TOKEN
            ),
            headers={
                "Content-Type": "application/json"
            },
            timeout=20
        )

        if not response.ok:

            return {
                "success": False,
                "error": response.text[:1000],
                "status": response.status_code
            }

        if response.status_code == 204:

            return {
                "success": True,
                "data": None
            }

        return {
            "success": True,
            "data": response.json()
        }

    except requests.RequestException:

        logger.exception("Zendesk API error")

        return {
            "success": False,
            "error": "Zendesk request failed."
        }

    except ValueError:

        return {
            "success": False,
            "error": "Invalid JSON response."
        }


# ==========================================
# ZENDESK LIST PHONE NUMBERS
# ==========================================

def zendesk_list_numbers():

    return zendesk_request(
        "GET",
        params={
            "minimal_mode": "true"
        }
    )


# ==========================================
# ZENDESK SEARCH AVAILABLE NUMBERS
# ==========================================

def zendesk_search_numbers(
    country,
    area_code=None,
    contains=None,
    toll_free=None
):

    params = {
        "country": country.upper()
    }

    if area_code:
        params["area_code"] = area_code

    if contains:
        params["contains"] = contains

    if toll_free is not None:
        params["toll_free"] = str(
            toll_free
        ).lower()

    return zendesk_request(
        "GET",
        "/search",
        params=params
    )


# ==========================================
# ZENDESK NUMBER DETAILS
# ==========================================

def zendesk_number_details(number_id):

    if not str(number_id).isdigit():

        return {
            "success": False,
            "error": "Invalid phone number ID."
        }

    return zendesk_request(
        "GET",
        f"/{number_id}",
        params={
            "include": "settings"
        }
    )


# ==========================================
# ZENDESK CREATE NUMBER
# ==========================================

def zendesk_create_number(token):

    if not token or len(token) > 200:

        return {
            "success": False,
            "error": "Invalid phone number token."
        }

    return zendesk_request(
        "POST",
        payload={
            "phone_number": {
                "token": token
            }
        }
    )


# ==========================================
# ZENDESK UPDATE NUMBER
# ==========================================

def zendesk_update_number(
    number_id,
    nickname
):

    if not str(number_id).isdigit():

        return {
            "success": False,
            "error": "Invalid phone number ID."
        }

    if not nickname or len(nickname) > 100:

        return {
            "success": False,
            "error": "Invalid nickname."
        }

    return zendesk_request(
        "PUT",
        f"/{number_id}",
        payload={
            "phone_number": {
                "nickname": nickname
            }
        }
    )


# ==========================================
# ZENDESK DELETE NUMBER
# ==========================================

def zendesk_delete_number(number_id):

    if not str(number_id).isdigit():

        return {
            "success": False,
            "error": "Invalid phone number ID."
        }

    return zendesk_request(
        "DELETE",
        f"/{number_id}"
    )


# ==========================================
# ZENDESK FORMAT RESPONSE
# ==========================================

def format_zendesk_response(result):

    if not result.get("success"):

        return (
            "❌ ZENDESK API ERROR\n\n"
            f"{result.get('error', 'Unknown error')}"
        )

    data = result.get("data")

    if data is None:
        return "✅ Operation completed successfully."

    return (
        "🛡️ ZENDESK API RESULT\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        + json.dumps(
            data,
            indent=2,
            ensure_ascii=False
        )[:3500]
    )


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
        "/mobile +919876543210\n\n"
        "Private Database Search:\n"
        "/record 9876543210\n\n"
        "Database Reload:\n"
        "/reload_records\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "☎️ ZENDESK COMMANDS\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "/zendesk - Phone Numbers List\n"
        "/zendesk_search US - Available Numbers\n"
        "/zendesk_details ID - Number Details\n"
        "/zendesk_create TOKEN - Create Number\n"
        "/zendesk_update ID NAME - Update Nickname\n"
        "/zendesk_delete ID - Delete Number"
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
        "/mobile +919876543210\n\n"
        "🔐 PRIVATE DATABASE\n\n"
        "/record 9876543210\n"
        "/reload_records\n\n"
        "☎️ ZENDESK COMMANDS\n\n"
        "/zendesk\n"
        "/zendesk_search US\n"
        "/zendesk_details 123\n"
        "/zendesk_create TOKEN\n"
        "/zendesk_update 123 Support\n"
        "/zendesk_delete 123"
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

        result = await asyncio.to_thread(
            mobile_lookup,
            raw_number
        )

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
# ZENDESK LIST COMMAND
# ==========================================

async def zendesk(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    await update.effective_message.reply_text(
        "🔄 Zendesk phone numbers प्राप्त हो रहे हैं..."
    )

    result = await asyncio.to_thread(
        zendesk_list_numbers
    )

    await update.effective_message.reply_text(
        format_zendesk_response(result)
    )


# ==========================================
# ZENDESK SEARCH COMMAND
# ==========================================

async def zendesk_search(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not context.args:

        await update.effective_message.reply_text(
            "Example: /zendesk_search US"
        )

        return

    country = context.args[0]

    if not re.fullmatch(r"[A-Za-z]{2}", country):

        await update.effective_message.reply_text(
            "❌ Invalid country code."
        )

        return

    result = await asyncio.to_thread(
        zendesk_search_numbers,
        country
    )

    await update.effective_message.reply_text(
        format_zendesk_response(result)
    )


# ==========================================
# ZENDESK DETAILS COMMAND
# ==========================================

async def zendesk_details(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not context.args:

        await update.effective_message.reply_text(
            "Example: /zendesk_details 123"
        )

        return

    result = await asyncio.to_thread(
        zendesk_number_details,
        context.args[0]
    )

    await update.effective_message.reply_text(
        format_zendesk_response(result)
    )


# ==========================================
# ZENDESK CREATE COMMAND
# ==========================================

async def zendesk_create(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not context.args:

        await update.effective_message.reply_text(
            "Example: /zendesk_create TOKEN"
        )

        return

    await update.effective_message.reply_text(
        "🔄 Zendesk number create हो रहा है..."
    )

    result = await asyncio.to_thread(
        zendesk_create_number,
        context.args[0]
    )

    await update.effective_message.reply_text(
        format_zendesk_response(result)
    )


# ==========================================
# ZENDESK UPDATE COMMAND
# ==========================================

async def zendesk_update(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if len(context.args) < 2:

        await update.effective_message.reply_text(
            "Example: /zendesk_update 123 Support"
        )

        return

    number_id = context.args[0]
    nickname = " ".join(context.args[1:])

    result = await asyncio.to_thread(
        zendesk_update_number,
        number_id,
        nickname
    )

    await update.effective_message.reply_text(
        format_zendesk_response(result)
    )


# ==========================================
# ZENDESK DELETE COMMAND
# ==========================================

async def zendesk_delete(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not context.args:

        await update.effective_message.reply_text(
            "Example: /zendesk_delete 123"
        )

        return

    await update.effective_message.reply_text(
        "⚠️ यह नंबर डिलीट करने की रिक्वेस्ट है।\n"
        "अगर आप अधिकृत हैं, तो अपने Zendesk अकाउंट में "
        "इस ऑपरेशन की पुष्टि करने के बाद API इस्तेमाल करें।\n\n"
        "इस बॉट में Delete कमांड जानबूझकर निष्क्रिय है।"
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

    # Mobile commands

    app.add_handler(
        CommandHandler("start", start)
    )

    app.add_handler(
        CommandHandler("help", help_command)
    )

    app.add_handler(
        CommandHandler("mobile", mobile)
    )

    # GitHub Private Database commands

    app.add_handler(
        CommandHandler("record", mobile_record)
    )

    app.add_handler(
        CommandHandler(
            "reload_records",
            reload_mobile_database
        )
    )

    # Zendesk commands

    app.add_handler(
        CommandHandler("zendesk", zendesk)
    )

    app.add_handler(
        CommandHandler(
            "zendesk_search",
            zendesk_search
        )
    )

    app.add_handler(
        CommandHandler(
            "zendesk_details",
            zendesk_details
        )
    )

    app.add_handler(
        CommandHandler(
            "zendesk_create",
            zendesk_create
        )
    )

    app.add_handler(
        CommandHandler(
            "zendesk_update",
            zendesk_update
        )
    )

    app.add_handler(
        CommandHandler(
            "zendesk_delete",
            zendesk_delete
        )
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
    print("🔐 GITHUB PRIVATE DATABASE ENABLED")
    print("☎️ ZENDESK API ENABLED")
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
