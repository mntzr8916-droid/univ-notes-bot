"""Quick search handler for student text queries."""

from telegram import Update
from telegram.ext import ContextTypes

from config import Config
from database import Database
from handlers.keyboards import main_menu_keyboard, search_results_keyboard
from handlers.subscription import ensure_subscribed


async def quick_search_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Search subjects and lecture notes when a student sends plain text."""
    if not update.message or not update.message.text:
        return

    db: Database = context.bot_data["db"]
    config: Config = context.bot_data["config"]
    user = update.effective_user
    if user:
        db.upsert_user(user.id, user.username, user.full_name)

    if not await ensure_subscribed(update, context):
        return

    query_text = update.message.text.strip()
    is_admin = bool(user and user.id in config.admin_ids)

    if len(query_text) < 2:
        await update.message.reply_text(
            "🔍 يرجى كتابة حرفين على الأقل للبحث عن المادة أو الملزمة.",
            reply_markup=main_menu_keyboard(is_admin=is_admin),
        )
        return

    results = db.search_materials_and_subjects(query_text, limit=12)
    materials = results["materials"]
    subjects = results["subjects"]

    if not materials and not subjects:
        await update.message.reply_text(
            f"❌ لم يتم العثور على نتائج مطابقة لـ «{query_text}».\n"
            "جرّب البحث بكلمة أخرى أو تصفح المراحل الدراسية.",
            reply_markup=main_menu_keyboard(is_admin=is_admin),
        )
        return

    await update.message.reply_text(
        f"🔍 نتائج البحث عن: «{query_text}»\n"
        f"تم العثور على {len(materials)} ملزمة و {len(subjects)} مادة:",
        reply_markup=search_results_keyboard(materials, subjects),
    )
