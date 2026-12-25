"""User navigation handlers: /start, /help, and inline keyboard hierarchy."""

from telegram import Update
from telegram.ext import ContextTypes

from config import Config
from database import Database
from handlers.keyboards import (
    courses_keyboard,
    departments_keyboard,
    main_menu_keyboard,
    materials_keyboard,
    stages_keyboard,
    subjects_keyboard,
)
from handlers.subscription import ensure_subscribed


def _register_user(update: Update, db: Database) -> None:
    user = update.effective_user
    if user:
        db.upsert_user(user.id, user.username, user.full_name)


def _welcome_text(first_name: str) -> str:
    return (
        f"أهلاً بك يا {first_name} في بوت الملازم الجامعية 🎓\n\n"
        "اختر من القائمة أدناه لتصفح المراحل والمواد، أو أرسل اسم المادة أو المحاضرة "
        "مباشرة للبحث السريع 🔍"
    )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db: Database = context.bot_data["db"]
    config: Config = context.bot_data["config"]
    _register_user(update, db)

    if not await ensure_subscribed(update, context):
        return

    user = update.effective_user
    is_admin = bool(user and user.id in config.admin_ids)
    first_name = user.first_name if user else "طالبنا العزيز"

    if update.message:
        await update.message.reply_text(
            _welcome_text(first_name),
            reply_markup=main_menu_keyboard(is_admin=is_admin),
        )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await ensure_subscribed(update, context):
        return
    if update.message:
        await update.message.reply_text(
            "📖 **طريقة استخدام البوت:**\n\n"
            "1️⃣ اضغط على «📚 تصفح المراحل الدراسية» واختر: المرحلة ← الكورس ← المادة ← الملزمة.\n"
            "2️⃣ أو أرسل أي كلمة من اسم المادة أو المحاضرة في المحادثة مباشرة وسأعرض لك النتائج فوراً 🔍.",
            parse_mode="Markdown",
        )


async def nav_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return

    db: Database = context.bot_data["db"]
    config: Config = context.bot_data["config"]
    _register_user(update, db)

    if not await ensure_subscribed(update, context):
        return

    await query.answer()
    data = query.data
    user = update.effective_user
    is_admin = bool(user and user.id in config.admin_ids)

    if data == "nav:home":
        first_name = user.first_name if user else "طالبنا العزيز"
        await query.edit_message_text(
            _welcome_text(first_name),
            reply_markup=main_menu_keyboard(is_admin=is_admin),
        )
        return

    if data == "nav:search_help":
        await query.edit_message_text(
            "🔍 **البحث السريع**\n\n"
            "أرسل الآن اسم المادة أو عنوان المحاضرة (كلمتين أو أكثر أو جزء من الاسم) "
            "وسأبحث لك في جميع المراحل والكورسات مباشرة.",
            parse_mode="Markdown",
            reply_markup=main_menu_keyboard(is_admin=is_admin),
        )
        return

    if data in ("nav:departments", "nav:stages"):
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "📭 لا توجد أقسام دراسية مضافة حالياً.",
                reply_markup=main_menu_keyboard(is_admin=is_admin),
            )
            return
        await query.edit_message_text(
            "🏥 اختر القسم الدراسي:",
            reply_markup=departments_keyboard(departments),
        )
        return

    if data.startswith("dept:"):
        department_id = int(data.split(":", 1)[1])
        dept = db.get_department(department_id)
        if not dept:
            await query.edit_message_text(
                "⚠️ هذا القسم غير موجود أو تم حذفه.",
                reply_markup=main_menu_keyboard(is_admin=is_admin),
            )
            return
        stages = db.get_stages(department_id)
        text = (
            f"🏥 القسم: **{dept['name']}**\n\n"
            + ("اختر المرحلة الدراسية:" if stages else "📭 لا توجد مراحل مضافة لهذا القسم بعد.")
        )
        await query.edit_message_text(
            text,
            parse_mode="Markdown",
            reply_markup=stages_keyboard(stages, department_id=department_id),
        )
        return

    if data.startswith("stage:"):
        stage_id = int(data.split(":", 1)[1])
        stage = db.get_stage(stage_id)
        if not stage:
            await query.edit_message_text(
                "⚠️ هذه المرحلة غير موجودة أو تم حذفها.",
                reply_markup=main_menu_keyboard(is_admin=is_admin),
            )
            return
        courses = db.get_courses(stage_id)
        text = (
            f"🏥 {stage['department_name']} ⬅️ 🎓 **{stage['name']}**\n\n"
            + ("اختر الكورس:" if courses else "📭 لا توجد كورسات مضافة لهذه المرحلة بعد.")
        )
        await query.edit_message_text(
            text,
            parse_mode="Markdown",
            reply_markup=courses_keyboard(courses, department_id=stage["department_id"]),
        )
        return

    if data.startswith("course:"):
        course_id = int(data.split(":", 1)[1])
        course = db.get_course(course_id)
        if not course:
            await query.edit_message_text(
                "⚠️ هذا الكورس غير موجود أو تم حذفه.",
                reply_markup=main_menu_keyboard(is_admin=is_admin),
            )
            return
        subjects = db.get_subjects(course_id)
        text = (
            f"🏥 {course['department_name']} ⬅️ 🎓 {course['stage_name']} ⬅️ 📖 **{course['name']}**\n\n"
            + ("اختر المادة:" if subjects else "📭 لا توجد مواد مضافة لهذا الكورس بعد.")
        )
        await query.edit_message_text(
            text,
            parse_mode="Markdown",
            reply_markup=subjects_keyboard(subjects, stage_id=course["stage_id"]),
        )
        return

    if data.startswith("subject:"):
        subject_id = int(data.split(":", 1)[1])
        subject = db.get_subject(subject_id)
        if not subject:
            await query.edit_message_text(
                "⚠️ هذه المادة غير موجودة أو تم حذفها.",
                reply_markup=main_menu_keyboard(is_admin=is_admin),
            )
            return
        materials = db.get_materials(subject_id)
        text = (
            f"🏥 {subject['department_name']} ⬅️ 🎓 {subject['stage_name']} ⬅️ 📖 {subject['course_name']} ⬅️ 📘 **{subject['name']}**\n\n"
            + (
                "اختر الملزمة لتحميلها (PDF):"
                if materials
                else "📭 لا توجد ملازم مرفوعة لهذه المادة بعد."
            )
        )
        await query.edit_message_text(
            text,
            parse_mode="Markdown",
            reply_markup=materials_keyboard(materials, course_id=subject["course_id"]),
        )
        return

    if data.startswith("material:"):
        material_id = int(data.split(":", 1)[1])
        material = db.get_material(material_id)
        if not material:
            await query.answer("⚠️ هذه الملزمة غير موجودة أو تم حذفها.", show_alert=True)
            return

        db.increment_downloads(material_id)
        caption = (
            f"📄 **{material['title']}**\n"
            f"📘 المادة: {material['subject_name']}\n"
            f"📖 {material['course_name']} — 🎓 {material['stage_name']} — 🏥 {material['department_name']}"
        )
        if query.message:
            await query.message.reply_document(
                document=material["file_id"],
                caption=caption,
                parse_mode="Markdown",
            )
