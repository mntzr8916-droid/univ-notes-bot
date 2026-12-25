"""Admin control panel handlers protected by ADMIN_ID."""

import asyncio
import html
import logging
import math
import sqlite3
from telegram import Update
from telegram.error import TelegramError
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config import Config
from database import Database
from handlers.keyboards import (
    admin_add_menu_keyboard,
    admin_cancel_keyboard,
    admin_del_menu_keyboard,
    admin_panel_keyboard,
    admin_select_items_keyboard,
    admin_users_keyboard,
)

logger = logging.getLogger(__name__)

# Conversation states
(
    WAIT_DEPT_NAME,
    WAIT_RENAME_DEPT_NAME,
    WAIT_STAGE_NAME,
    WAIT_COURSE_NAME,
    WAIT_SUBJECT_NAME,
    WAIT_PDF_FILE,
    WAIT_PDF_TITLE,
    WAIT_BROADCAST_MSG,
) = range(8)


def is_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    config: Config = context.bot_data["config"]
    user = update.effective_user
    return bool(user and user.id in config.admin_ids)


async def _reject_non_admin(update: Update) -> None:
    if update.callback_query:
        await update.callback_query.answer("⛔ هذا القسم مخصص للأدمن فقط.", show_alert=True)
    elif update.message:
        await update.message.reply_text("⛔ هذا الأمر مخصص للأدمن فقط.")


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_admin(update, context):
        await _reject_non_admin(update)
        return ConversationHandler.END

    if update.message:
        await update.message.reply_text(
            "⚙️ **لوحة تحكم الأدمن**\nاختر العملية المطلوبة:",
            parse_mode="Markdown",
            reply_markup=admin_panel_keyboard(),
        )
    return ConversationHandler.END


async def admin_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    if update.callback_query:
        await update.callback_query.answer("تم الإلغاء")
        await update.callback_query.edit_message_text(
            "⚙️ **لوحة تحكم الأدمن**\nتم إلغاء العملية.",
            parse_mode="Markdown",
            reply_markup=admin_panel_keyboard(),
        )
    elif update.message:
        await update.message.reply_text(
            "❌ تم إلغاء العملية.",
            reply_markup=admin_panel_keyboard(),
        )
    return ConversationHandler.END


async def admin_callback_router(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if not query or not query.data:
        return ConversationHandler.END

    if not is_admin(update, context):
        await _reject_non_admin(update)
        return ConversationHandler.END

    await query.answer()
    db: Database = context.bot_data["db"]
    data = query.data

    # ── Main Admin Menus & Stats ───────────────────────────────────────────
    if data == "admin:panel":
        context.user_data.clear()
        await query.edit_message_text(
            "⚙️ **لوحة تحكم الأدمن**\nاختر العملية المطلوبة:",
            parse_mode="Markdown",
            reply_markup=admin_panel_keyboard(),
        )
        return ConversationHandler.END

    if data == "admin:stats":
        stats = db.get_stats()
        await query.edit_message_text(
            "📊 **إحصائيات البوت:**\n\n"
            f"👥 عدد المستخدمين: `{stats['users_count']}`\n"
            f"🏥 الأقسام: `{stats['departments_count']}`\n"
            f"🎓 المراحل الدراسية: `{stats['stages_count']}`\n"
            f"📖 الكورسات: `{stats['courses_count']}`\n"
            f"📘 المواد: `{stats['subjects_count']}`\n"
            f"📄 الملازم (PDF): `{stats['materials_count']}`\n"
            f"⬇️ إجمالي التحميلات: `{stats['total_downloads']}`",
            parse_mode="Markdown",
            reply_markup=admin_panel_keyboard(),
        )
        return ConversationHandler.END

    if data.startswith("admin:users:"):
        page_size = 20
        try:
            page = max(0, int(data.split(":", 2)[2]))
        except ValueError:
            page = 0

        users, total = db.get_users_paginated(limit=page_size, offset=page * page_size)
        if total == 0:
            await query.edit_message_text(
                "👥 لا يوجد مستخدمون مسجلون حتى الآن.",
                reply_markup=admin_panel_keyboard(),
            )
            return ConversationHandler.END

        total_pages = max(1, math.ceil(total / page_size))
        if page >= total_pages:
            page = total_pages - 1
            users, total = db.get_users_paginated(limit=page_size, offset=page * page_size)

        lines = [
            f"👥 <b>قائمة المستخدمين ({total})</b> — صفحة {page + 1}/{total_pages}\n"
        ]
        start_idx = page * page_size + 1
        for i, u in enumerate(users, start=start_idx):
            name = html.escape(str(u.get("full_name") or "بدون اسم"))
            username = u.get("username")
            user_id = u["user_id"]
            joined = str(u.get("joined_at") or "").split(" ")[0]
            if username:
                uname_str = f"@{html.escape(str(username))}"
            else:
                uname_str = "بدون يوزر"
            lines.append(
                f"{i}. <b>{name}</b> ({uname_str})\n"
                f"   ID: <code>{user_id}</code> | {joined}"
            )

        await query.edit_message_text(
            "\n".join(lines),
            parse_mode="HTML",
            reply_markup=admin_users_keyboard(page, total_pages),
        )
        return ConversationHandler.END

    if data == "admin:add_menu":
        await query.edit_message_text(
            "➕ **إضافة أقسام ومواد:**",
            parse_mode="Markdown",
            reply_markup=admin_add_menu_keyboard(),
        )
        return ConversationHandler.END

    if data == "admin:del_menu":
        await query.edit_message_text(
            "🗑 **حذف أقسام وملازم:**\n⚠️ تنبيه: حذف قسم أو مرحلة أو كورس أو مادة سيحذف ما بداخلها.",
            parse_mode="Markdown",
            reply_markup=admin_del_menu_keyboard(),
        )
        return ConversationHandler.END

    # ── Add Flows ──────────────────────────────────────────────────────────
    if data == "admin:add_dept":
        await query.edit_message_text(
            "🏥 أرسل الآن اسم **القسم** الجديد (مثال: قسم الأشعة أو قسم التخدير):",
            parse_mode="Markdown",
            reply_markup=admin_cancel_keyboard(),
        )
        return WAIT_DEPT_NAME

    if data == "admin:rename_dept":
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "📭 لا توجد أقسام لتعديل اسمها.",
                reply_markup=admin_panel_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "✏️ اختر القسم الذي تريد تعديل اسمه:",
            reply_markup=admin_select_items_keyboard(
                departments, prefix="adm_ren_dept", back_callback="admin:panel", icon="🏥"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_ren_dept:"):
        department_id = int(data.split(":", 1)[1])
        dept = db.get_department(department_id)
        if not dept:
            await query.edit_message_text(
                "⚠️ هذا القسم غير موجود أو تم حذفه.",
                reply_markup=admin_panel_keyboard(),
            )
            return ConversationHandler.END
        context.user_data["rename_dept_id"] = department_id
        await query.edit_message_text(
            f"✏️ أرسل الآن الاسم الجديد للقسم «{dept['name']}»:",
            reply_markup=admin_cancel_keyboard(),
        )
        return WAIT_RENAME_DEPT_NAME

    if data == "admin:add_stage":
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "⚠️ يجب إضافة قسم أولاً (مثل: قسم الأشعة).",
                reply_markup=admin_add_menu_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🏥 اختر القسم الذي تريد إضافة مرحلة دراسية إليه:",
            reply_markup=admin_select_items_keyboard(
                departments, prefix="adm_st_dept", back_callback="admin:add_menu", icon="🏥"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_st_dept:"):
        department_id = int(data.split(":", 1)[1])
        context.user_data["target_dept_id"] = department_id
        await query.edit_message_text(
            "🎓 أرسل الآن اسم **المرحلة الدراسية** الجديدة (مثال: المرحلة الأولى):",
            parse_mode="Markdown",
            reply_markup=admin_cancel_keyboard(),
        )
        return WAIT_STAGE_NAME

    if data == "admin:add_course":
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "⚠️ يجب إضافة قسم أولاً.",
                reply_markup=admin_add_menu_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🏥 اختر القسم:",
            reply_markup=admin_select_items_keyboard(
                departments, prefix="adm_c_dept", back_callback="admin:add_menu", icon="🏥"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_c_dept:"):
        department_id = int(data.split(":", 1)[1])
        stages = db.get_stages(department_id)
        if not stages:
            await query.edit_message_text(
                "⚠️ لا توجد مراحل في هذا القسم. أضف مرحلة أولاً.",
                reply_markup=admin_add_menu_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🎓 اختر المرحلة التي تريد إضافة كورس إليها:",
            reply_markup=admin_select_items_keyboard(
                stages, prefix="adm_c_stage", back_callback="admin:add_course", icon="🎓"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_c_stage:"):
        stage_id = int(data.split(":", 1)[1])
        context.user_data["target_stage_id"] = stage_id
        await query.edit_message_text(
            "📖 أرسل الآن اسم **الكورس** الجديد (مثال: الكورس الأول):",
            parse_mode="Markdown",
            reply_markup=admin_cancel_keyboard(),
        )
        return WAIT_COURSE_NAME

    if data == "admin:add_subject":
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "⚠️ يجب إضافة قسم أولاً.",
                reply_markup=admin_add_menu_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🏥 اختر القسم:",
            reply_markup=admin_select_items_keyboard(
                departments, prefix="adm_s_dept", back_callback="admin:add_menu", icon="🏥"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_s_dept:"):
        department_id = int(data.split(":", 1)[1])
        stages = db.get_stages(department_id)
        if not stages:
            await query.edit_message_text(
                "⚠️ لا توجد مراحل في هذا القسم. أضف مرحلة أولاً.",
                reply_markup=admin_add_menu_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🎓 اختر المرحلة:",
            reply_markup=admin_select_items_keyboard(
                stages, prefix="adm_s_stage", back_callback="admin:add_subject", icon="🎓"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_s_stage:"):
        stage_id = int(data.split(":", 1)[1])
        courses = db.get_courses(stage_id)
        if not courses:
            await query.edit_message_text(
                "⚠️ لا توجد كورسات في هذه المرحلة. أضف كورساً أولاً.",
                reply_markup=admin_add_menu_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "📖 اختر الكورس:",
            reply_markup=admin_select_items_keyboard(
                courses, prefix="adm_s_course", back_callback="admin:add_subject", icon="📖"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_s_course:"):
        course_id = int(data.split(":", 1)[1])
        context.user_data["target_course_id"] = course_id
        await query.edit_message_text(
            "📘 أرسل الآن اسم **المادة** الجديدة (مثال: هياكل البيانات):",
            parse_mode="Markdown",
            reply_markup=admin_cancel_keyboard(),
        )
        return WAIT_SUBJECT_NAME

    # ── Upload PDF Flow ────────────────────────────────────────────────────
    if data == "admin:upload":
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "⚠️ لا توجد أقسام بعد. أضف قسماً ومرحلة وكورساً ومادة أولاً.",
                reply_markup=admin_panel_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "📤 **رفع ملزمة جديدة**\nاختر القسم الدراسي:",
            parse_mode="Markdown",
            reply_markup=admin_select_items_keyboard(
                departments, prefix="adm_u_dept", back_callback="admin:panel", icon="🏥"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_u_dept:"):
        department_id = int(data.split(":", 1)[1])
        stages = db.get_stages(department_id)
        if not stages:
            await query.edit_message_text(
                "⚠️ لا توجد مراحل في هذا القسم.",
                reply_markup=admin_panel_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🎓 اختر المرحلة الدراسية:",
            reply_markup=admin_select_items_keyboard(
                stages, prefix="adm_u_stage", back_callback="admin:upload", icon="🎓"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_u_stage:"):
        stage_id = int(data.split(":", 1)[1])
        courses = db.get_courses(stage_id)
        if not courses:
            await query.edit_message_text(
                "⚠️ لا توجد كورسات في هذه المرحلة.",
                reply_markup=admin_panel_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "📖 اختر الكورس:",
            reply_markup=admin_select_items_keyboard(
                courses, prefix="adm_u_course", back_callback="admin:upload", icon="📖"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_u_course:"):
        course_id = int(data.split(":", 1)[1])
        subjects = db.get_subjects(course_id)
        if not subjects:
            await query.edit_message_text(
                "⚠️ لا توجد مواد في هذا الكورس.",
                reply_markup=admin_panel_keyboard(),
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "📘 اختر المادة:",
            reply_markup=admin_select_items_keyboard(
                subjects, prefix="adm_u_subj", back_callback="admin:upload", icon="📘"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_u_subj:"):
        subject_id = int(data.split(":", 1)[1])
        context.user_data["upload_subject_id"] = subject_id
        await query.edit_message_text(
            "📄 أرسل الآن ملف **PDF** للملزمة:\n"
            "(سيتم حفظ `file_id` فقط دون استهلاك مساحة التخزين)",
            parse_mode="Markdown",
            reply_markup=admin_cancel_keyboard(),
        )
        return WAIT_PDF_FILE

    # ── Delete Flows ───────────────────────────────────────────────────────
    if data == "admin:del_dept":
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "📭 لا توجد أقسام لحذفها.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🗑 اختر القسم لحذفه:",
            reply_markup=admin_select_items_keyboard(
                departments, prefix="adm_del_dept", back_callback="admin:del_menu", icon="🗑"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_del_dept:"):
        department_id = int(data.split(":", 1)[1])
        db.delete_department(department_id)
        await query.edit_message_text(
            "✅ تم حذف القسم بنجاح.", reply_markup=admin_del_menu_keyboard()
        )
        return ConversationHandler.END

    if data == "admin:del_stage":
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "📭 لا توجد أقسام.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🏥 اختر القسم لعرض مراحله:",
            reply_markup=admin_select_items_keyboard(
                departments, prefix="adm_dst_dept", back_callback="admin:del_menu", icon="🏥"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_dst_dept:"):
        department_id = int(data.split(":", 1)[1])
        stages = db.get_stages(department_id)
        if not stages:
            await query.edit_message_text(
                "📭 لا توجد مراحل في هذا القسم.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🗑 اختر المرحلة لحذفها:",
            reply_markup=admin_select_items_keyboard(
                stages, prefix="adm_del_stage", back_callback="admin:del_stage", icon="🗑"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_del_stage:"):
        stage_id = int(data.split(":", 1)[1])
        db.delete_stage(stage_id)
        await query.edit_message_text(
            "✅ تم حذف المرحلة بنجاح.", reply_markup=admin_del_menu_keyboard()
        )
        return ConversationHandler.END

    if data == "admin:del_course":
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "📭 لا توجد أقسام.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🏥 اختر القسم:",
            reply_markup=admin_select_items_keyboard(
                departments, prefix="adm_dc_dept", back_callback="admin:del_menu", icon="🏥"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_dc_dept:"):
        department_id = int(data.split(":", 1)[1])
        stages = db.get_stages(department_id)
        if not stages:
            await query.edit_message_text(
                "📭 لا توجد مراحل في هذا القسم.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🎓 اختر المرحلة لعرض كورساتها:",
            reply_markup=admin_select_items_keyboard(
                stages, prefix="adm_dc_stage", back_callback="admin:del_course", icon="🎓"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_dc_stage:"):
        stage_id = int(data.split(":", 1)[1])
        courses = db.get_courses(stage_id)
        if not courses:
            await query.edit_message_text(
                "📭 لا توجد كورسات في هذه المرحلة.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🗑 اختر الكورس لحذفه:",
            reply_markup=admin_select_items_keyboard(
                courses, prefix="adm_del_course", back_callback="admin:del_course", icon="🗑"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_del_course:"):
        course_id = int(data.split(":", 1)[1])
        db.delete_course(course_id)
        await query.edit_message_text(
            "✅ تم حذف الكورس بنجاح.", reply_markup=admin_del_menu_keyboard()
        )
        return ConversationHandler.END

    if data == "admin:del_subject":
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "📭 لا توجد أقسام.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🏥 اختر القسم:",
            reply_markup=admin_select_items_keyboard(
                departments, prefix="adm_ds_dept", back_callback="admin:del_menu", icon="🏥"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_ds_dept:"):
        department_id = int(data.split(":", 1)[1])
        stages = db.get_stages(department_id)
        if not stages:
            await query.edit_message_text(
                "📭 لا توجد مراحل في هذا القسم.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🎓 اختر المرحلة:",
            reply_markup=admin_select_items_keyboard(
                stages, prefix="adm_ds_stage", back_callback="admin:del_subject", icon="🎓"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_ds_stage:"):
        stage_id = int(data.split(":", 1)[1])
        courses = db.get_courses(stage_id)
        if not courses:
            await query.edit_message_text(
                "📭 لا توجد كورسات في هذه المرحلة.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "📖 اختر الكورس:",
            reply_markup=admin_select_items_keyboard(
                courses, prefix="adm_ds_course", back_callback="admin:del_subject", icon="📖"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_ds_course:"):
        course_id = int(data.split(":", 1)[1])
        subjects = db.get_subjects(course_id)
        if not subjects:
            await query.edit_message_text(
                "📭 لا توجد مواد في هذا الكورس.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🗑 اختر المادة لحذفها:",
            reply_markup=admin_select_items_keyboard(
                subjects, prefix="adm_del_subject", back_callback="admin:del_subject", icon="🗑"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_del_subject:"):
        subject_id = int(data.split(":", 1)[1])
        db.delete_subject(subject_id)
        await query.edit_message_text(
            "✅ تم حذف المادة بنجاح.", reply_markup=admin_del_menu_keyboard()
        )
        return ConversationHandler.END

    if data == "admin:del_material":
        departments = db.get_departments()
        if not departments:
            await query.edit_message_text(
                "📭 لا توجد أقسام.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🏥 اختر القسم:",
            reply_markup=admin_select_items_keyboard(
                departments, prefix="adm_dm_dept", back_callback="admin:del_menu", icon="🏥"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_dm_dept:"):
        department_id = int(data.split(":", 1)[1])
        stages = db.get_stages(department_id)
        if not stages:
            await query.edit_message_text(
                "📭 لا توجد مراحل في هذا القسم.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🎓 اختر المرحلة:",
            reply_markup=admin_select_items_keyboard(
                stages, prefix="adm_dm_stage", back_callback="admin:del_material", icon="🎓"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_dm_stage:"):
        stage_id = int(data.split(":", 1)[1])
        courses = db.get_courses(stage_id)
        if not courses:
            await query.edit_message_text(
                "📭 لا توجد كورسات في هذه المرحلة.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "📖 اختر الكورس:",
            reply_markup=admin_select_items_keyboard(
                courses, prefix="adm_dm_course", back_callback="admin:del_material", icon="📖"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_dm_course:"):
        course_id = int(data.split(":", 1)[1])
        subjects = db.get_subjects(course_id)
        await query.edit_message_text(
            "📘 اختر المادة:",
            reply_markup=admin_select_items_keyboard(
                subjects, prefix="adm_dm_subj", back_callback="admin:del_material", icon="📘"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_dm_subj:"):
        subject_id = int(data.split(":", 1)[1])
        materials = db.get_materials(subject_id)
        if not materials:
            await query.edit_message_text(
                "📭 لا توجد ملازم في هذه المادة.", reply_markup=admin_del_menu_keyboard()
            )
            return ConversationHandler.END
        await query.edit_message_text(
            "🗑 اختر الملزمة لحذفها:",
            reply_markup=admin_select_items_keyboard(
                materials, prefix="adm_del_mat", back_callback="admin:del_material", icon="🗑"
            ),
        )
        return ConversationHandler.END

    if data.startswith("adm_del_mat:"):
        material_id = int(data.split(":", 1)[1])
        db.delete_material(material_id)
        await query.edit_message_text(
            "✅ تم حذف الملزمة بنجاح.", reply_markup=admin_del_menu_keyboard()
        )
        return ConversationHandler.END

    # ── Broadcast Flow ─────────────────────────────────────────────────────
    if data == "admin:broadcast":
        await query.edit_message_text(
            "📢 **إرسال إشعار جماعي**\n"
            "أرسل الآن الرسالة التي تريد إرسالها لجميع المستخدمين (نص، صورة، أو ملف):",
            parse_mode="Markdown",
            reply_markup=admin_cancel_keyboard(),
        )
        return WAIT_BROADCAST_MSG

    return ConversationHandler.END


# ── Conversation Input Handlers ────────────────────────────────────────────


async def receive_dept_name(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message or not update.message.text:
        return WAIT_DEPT_NAME
    db: Database = context.bot_data["db"]
    name = update.message.text.strip()
    try:
        db.add_department(name)
        await update.message.reply_text(
            f"✅ تم إضافة القسم «{name}» بنجاح.",
            reply_markup=admin_add_menu_keyboard(),
        )
    except sqlite3.IntegrityError:
        await update.message.reply_text(
            f"⚠️ القسم «{name}» موجود مسبقاً.",
            reply_markup=admin_add_menu_keyboard(),
        )
    return ConversationHandler.END


async def receive_rename_dept_name(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message or not update.message.text:
        return WAIT_RENAME_DEPT_NAME
    db: Database = context.bot_data["db"]
    department_id = context.user_data.get("rename_dept_id")
    if not department_id:
        return await admin_cancel(update, context)
    new_name = update.message.text.strip()
    try:
        updated = db.rename_department(department_id, new_name)
        if updated:
            await update.message.reply_text(
                f"✅ تم تغيير اسم القسم إلى «{new_name}» بنجاح.",
                reply_markup=admin_panel_keyboard(),
            )
        else:
            await update.message.reply_text(
                "⚠️ لم يتم العثور على القسم.",
                reply_markup=admin_panel_keyboard(),
            )
    except sqlite3.IntegrityError:
        await update.message.reply_text(
            f"⚠️ يوجد قسم آخر باسم «{new_name}» مسبقاً.",
            reply_markup=admin_panel_keyboard(),
        )
    context.user_data.clear()
    return ConversationHandler.END


async def receive_stage_name(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message or not update.message.text:
        return WAIT_STAGE_NAME
    db: Database = context.bot_data["db"]
    department_id = context.user_data.get("target_dept_id")
    if not department_id:
        return await admin_cancel(update, context)
    name = update.message.text.strip()
    try:
        db.add_stage(department_id, name)
        await update.message.reply_text(
            f"✅ تم إضافة المرحلة «{name}» بنجاح.",
            reply_markup=admin_add_menu_keyboard(),
        )
    except sqlite3.IntegrityError:
        await update.message.reply_text(
            f"⚠️ المرحلة «{name}» موجودة مسبقاً في هذا القسم.",
            reply_markup=admin_add_menu_keyboard(),
        )
    context.user_data.clear()
    return ConversationHandler.END


async def receive_course_name(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message or not update.message.text:
        return WAIT_COURSE_NAME
    db: Database = context.bot_data["db"]
    stage_id = context.user_data.get("target_stage_id")
    if not stage_id:
        return await admin_cancel(update, context)
    name = update.message.text.strip()
    try:
        db.add_course(stage_id, name)
        await update.message.reply_text(
            f"✅ تم إضافة الكورس «{name}» بنجاح.",
            reply_markup=admin_add_menu_keyboard(),
        )
    except sqlite3.IntegrityError:
        await update.message.reply_text(
            f"⚠️ الكورس «{name}» موجود مسبقاً في هذه المرحلة.",
            reply_markup=admin_add_menu_keyboard(),
        )
    context.user_data.clear()
    return ConversationHandler.END


async def receive_subject_name(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message or not update.message.text:
        return WAIT_SUBJECT_NAME
    db: Database = context.bot_data["db"]
    course_id = context.user_data.get("target_course_id")
    if not course_id:
        return await admin_cancel(update, context)
    name = update.message.text.strip()
    try:
        db.add_subject(course_id, name)
        await update.message.reply_text(
            f"✅ تم إضافة المادة «{name}» بنجاح.",
            reply_markup=admin_add_menu_keyboard(),
        )
    except sqlite3.IntegrityError:
        await update.message.reply_text(
            f"⚠️ المادة «{name}» موجودة مسبقاً في هذا الكورس.",
            reply_markup=admin_add_menu_keyboard(),
        )
    context.user_data.clear()
    return ConversationHandler.END


async def receive_pdf_file(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message or not update.message.document:
        if update.message:
            await update.message.reply_text(
                "⚠️ يرجى إرسال ملف PDF صالح.",
                reply_markup=admin_cancel_keyboard(),
            )
        return WAIT_PDF_FILE

    doc = update.message.document
    is_pdf = (doc.mime_type == "application/pdf") or (
        bool(doc.file_name) and doc.file_name.lower().endswith(".pdf")
    )
    if not is_pdf:
        await update.message.reply_text(
            "⚠️ الملف المرسل ليس بصيغة PDF. يرجى إرسال ملف PDF فقط.",
            reply_markup=admin_cancel_keyboard(),
        )
        return WAIT_PDF_FILE

    context.user_data["pdf_file_id"] = doc.file_id
    context.user_data["pdf_file_name"] = doc.file_name or "lecture.pdf"
    context.user_data["pdf_file_size"] = doc.file_size or 0

    await update.message.reply_text(
        "📝 أرسل الآن **عنوان الملزمة** الذي سيظهر للطلاب\n"
        "(أو أرسل `.` لاستخدام اسم الملف الأصلي: "
        f"`{context.user_data['pdf_file_name']}`):",
        parse_mode="Markdown",
        reply_markup=admin_cancel_keyboard(),
    )
    return WAIT_PDF_TITLE


async def receive_pdf_title(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message or not update.message.text:
        return WAIT_PDF_TITLE

    db: Database = context.bot_data["db"]
    subject_id = context.user_data.get("upload_subject_id")
    file_id = context.user_data.get("pdf_file_id")
    file_name = context.user_data.get("pdf_file_name", "lecture.pdf")
    file_size = context.user_data.get("pdf_file_size", 0)

    if not subject_id or not file_id:
        return await admin_cancel(update, context)

    raw_title = update.message.text.strip()
    title = file_name.rsplit(".", 1)[0] if raw_title == "." else raw_title

    db.add_material(
        subject_id=subject_id,
        title=title,
        file_id=file_id,
        file_name=file_name,
        file_size=file_size,
    )
    context.user_data.clear()

    await update.message.reply_text(
        f"✅ تم حفظ الملزمة «{title}» بنجاح باستخدام `file_id`!",
        parse_mode="Markdown",
        reply_markup=admin_panel_keyboard(),
    )
    return ConversationHandler.END


async def receive_broadcast_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message:
        return WAIT_BROADCAST_MSG

    db: Database = context.bot_data["db"]
    user_ids = db.get_all_user_ids()
    if not user_ids:
        await update.message.reply_text(
            "📭 لا يوجد مستخدمون مسجلون لإرسال الإشعار إليهم.",
            reply_markup=admin_panel_keyboard(),
        )
        return ConversationHandler.END

    status_msg = await update.message.reply_text(
        f"⏳ جاري إرسال الإشعار إلى {len(user_ids)} مستخدم..."
    )

    sent = 0
    failed = 0
    for uid in user_ids:
        try:
            await context.bot.copy_message(
                chat_id=uid,
                from_chat_id=update.message.chat_id,
                message_id=update.message.message_id,
            )
            sent += 1
        except TelegramError as exc:
            logger.debug("Broadcast failed for %s: %s", uid, exc)
            failed += 1
        await asyncio.sleep(0.05)

    await status_msg.edit_text(
        f"✅ **اكتمل الإشعار الجماعي:**\n"
        f"• تم الإرسال بنجاح: `{sent}`\n"
        f"• فشل الإرسال (حظر البوت/حساب محذوف): `{failed}`",
        parse_mode="Markdown",
        reply_markup=admin_panel_keyboard(),
    )
    return ConversationHandler.END


def build_admin_conversation_handler() -> ConversationHandler:
    """Create the ConversationHandler for all admin panel actions."""
    return ConversationHandler(
        entry_points=[
            CommandHandler("admin", admin_command),
            CallbackQueryHandler(admin_callback_router, pattern=r"^(admin:|adm_)"),
        ],
        states={
            WAIT_DEPT_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_dept_name)
            ],
            WAIT_RENAME_DEPT_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_rename_dept_name)
            ],
            WAIT_STAGE_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_stage_name)
            ],
            WAIT_COURSE_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_course_name)
            ],
            WAIT_SUBJECT_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_subject_name)
            ],
            WAIT_PDF_FILE: [
                MessageHandler(filters.Document.ALL, receive_pdf_file),
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_pdf_file),
            ],
            WAIT_PDF_TITLE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_pdf_title)
            ],
            WAIT_BROADCAST_MSG: [
                MessageHandler(
                    (filters.TEXT | filters.PHOTO | filters.Document.ALL | filters.VIDEO)
                    & ~filters.COMMAND,
                    receive_broadcast_message,
                )
            ],
        },
        fallbacks=[
            CallbackQueryHandler(admin_cancel, pattern=r"^admin:cancel$"),
            CallbackQueryHandler(admin_callback_router, pattern=r"^(admin:|adm_)"),
            CommandHandler("cancel", admin_cancel),
            CommandHandler("admin", admin_command),
        ],
        allow_reentry=True,
    )
