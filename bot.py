import os
import re
import logging
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("freecode-hunter")

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
OWNER_CHAT_ID = os.environ.get("OWNER_CHAT_ID", "").strip()

KEYWORDS = re.compile(
    r"\b(free\s*code|promo\s*code|bonus\s*code|no[\s-]?deposit|free\s*spins?|"
    r"เครดิตฟรี|код|бонус|промокод)\b|كود|اكواد|أكواد|مجاني|مكافأة|بونص",
    re.IGNORECASE,
)
CODE_LABEL = re.compile(
    r"(?:code|promo|bonus|كود|الكود|رمز)\s*[:：=\-]\s*([A-Z0-9][A-Z0-9_-]{3,24})",
    re.IGNORECASE,
)
URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)

# Prevent duplicate alerts during the current process lifetime.
seen = set()
MAX_SEEN = 2000


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    await update.message.reply_text(
        "أهلاً! بوت FreeCode Hunter جاهز.\n"
        f"رقم محادثتك (OWNER_CHAT_ID): {chat.id}\n\n"
        "انسخ الرقم وضعه في متغير OWNER_CHAT_ID في إعدادات الاستضافة."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "أضفني إلى المجموعات التي تسمح لك بإضافة البوتات إليها. "
        "سأبحث في الرسائل الجديدة عن كلمات وأكواد العروض، ثم أرسل المطابقات إلى صاحب البوت."
    )


async def scan_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not OWNER_CHAT_ID:
        return
    message = update.effective_message
    chat = update.effective_chat
    if not message or not chat or chat.type == "private":
        return

    body = message.text or message.caption or ""
    if not body or not KEYWORDS.search(body):
        return

    codes = CODE_LABEL.findall(body)
    urls = URL_RE.findall(body)
    # If no clearly-labelled code is present, still send a keyword alert for manual review.
    normalized = re.sub(r"\s+", " ", body).strip()
    fingerprint = f"{chat.id}:{message.message_id}:{normalized[:300]}"
    if fingerprint in seen:
        return
    seen.add(fingerprint)
    if len(seen) > MAX_SEEN:
        seen.clear()
        seen.add(fingerprint)

    code_text = ", ".join(dict.fromkeys(codes)) if codes else "لم أستطع تحديد كود واضح؛ راجع نص الرسالة"
    source = f"{chat.title or 'مجموعة'}"
    if chat.username:
        source += f" (@{chat.username})"
    source_link = f"https://t.me/{chat.username}/{message.message_id}" if chat.username else "رابط مباشر غير متاح للمجموعة الخاصة"

    text = (
        "🎁 رصدت رسالة قد تحتوي على عرض أو كود\n\n"
        f"المجموعة: {source}\n"
        f"الكود: {code_text}\n"
        f"المصدر: {source_link}\n\n"
        f"نص الرسالة:\n{normalized[:2500]}"
    )
    if urls:
        text += "\n\nالروابط: " + " ".join(dict.fromkeys(urls[:5]))

    try:
        await context.bot.send_message(chat_id=int(OWNER_CHAT_ID), text=text, disable_web_page_preview=True)
    except Exception:
        log.exception("Could not send alert to OWNER_CHAT_ID")


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Missing BOT_TOKEN environment variable")
    if not OWNER_CHAT_ID:
        log.warning("OWNER_CHAT_ID is empty; group alerts will not be delivered until configured")

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & (filters.TEXT | filters.CAPTION), scan_group_message))
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
