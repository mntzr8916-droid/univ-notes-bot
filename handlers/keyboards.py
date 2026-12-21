"""Arabic inline keyboard builders for user navigation, search, subscription, and admin panel."""

from typing import Any
from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def _chunk_buttons(
    buttons: list[InlineKeyboardButton], cols: int = 2
) -> list[list[InlineKeyboardButton]]:
    return [buttons[i : i + cols] for i in range(0, len(buttons), cols)]


def main_menu_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton("📚 تصفح المراحل الدراسية", callback_data="nav:stages")],
        [InlineKeyboardButton("🔍 البحث السريع", callback_data="nav:search_help")],
    ]
    if is_admin:
        rows.append(
            [InlineKeyboardButton("⚙️ لوحة تحكم الأدمن", callback_data="admin:panel")]
        )
    return InlineKeyboardMarkup(rows)


def stages_keyboard(stages: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(f"🎓 {s['name']}", callback_data=f"stage:{s['id']}")
        for s in stages
    ]
    rows = _chunk_buttons(buttons, cols=2)
    rows.append([InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="nav:home")])
    return InlineKeyboardMarkup(rows)


def courses_keyboard(
    courses: list[dict[str, Any]],
) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(f"📖 {c['name']}", callback_data=f"course:{c['id']}")
        for c in courses
    ]
    rows = _chunk_buttons(buttons, cols=2)
    rows.append(
        [
            InlineKeyboardButton("🔙 رجوع", callback_data="nav:stages"),
            InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="nav:home"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def subjects_keyboard(
    subjects: list[dict[str, Any]], stage_id: int
) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(f"📘 {sub['name']}", callback_data=f"subject:{sub['id']}")
        for sub in subjects
    ]
    rows = _chunk_buttons(buttons, cols=2)
    rows.append(
        [
            InlineKeyboardButton("🔙 رجوع", callback_data=f"stage:{stage_id}"),
            InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="nav:home"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def materials_keyboard(
    materials: list[dict[str, Any]], course_id: int
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                f"📄 {m['title']}", callback_data=f"material:{m['id']}"
            )
        ]
        for m in materials
    ]
    rows.append(
        [
            InlineKeyboardButton("🔙 رجوع", callback_data=f"course:{course_id}"),
            InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="nav:home"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def search_results_keyboard(
    materials: list[dict[str, Any]], subjects: list[dict[str, Any]]
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for m in materials:
        rows.append(
            [
                InlineKeyboardButton(
                    f"📄 {m['title']} ({m['subject_name']})",
                    callback_data=f"material:{m['id']}",
                )
            ]
        )
    for sub in subjects:
        rows.append(
            [
                InlineKeyboardButton(
                    f"📘 مادة: {sub['name']} ({sub['stage_name']})",
                    callback_data=f"subject:{sub['id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="nav:home")])
    return InlineKeyboardMarkup(rows)


def subscription_keyboard(channel_url: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if channel_url:
        rows.append([InlineKeyboardButton("📢 اشترك في القناة", url=channel_url)])
    rows.append(
        [InlineKeyboardButton("✅ تحققت من الاشتراك", callback_data="check_sub")]
    )
    return InlineKeyboardMarkup(rows)


# ── Admin Keyboards ────────────────────────────────────────────────────────


def admin_panel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("📊 الإحصائيات", callback_data="admin:stats"),
                InlineKeyboardButton("📢 إشعار جماعي", callback_data="admin:broadcast"),
            ],
            [
                InlineKeyboardButton("📤 رفع ملزمة PDF", callback_data="admin:upload"),
            ],
            [
                InlineKeyboardButton("➕ إضافة قسم / مادة", callback_data="admin:add_menu"),
                InlineKeyboardButton("🗑 حذف قسم / ملزمة", callback_data="admin:del_menu"),
            ],
            [InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="nav:home")],
        ]
    )


def admin_add_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("➕ إضافة مرحلة دراسية", callback_data="admin:add_stage")],
            [InlineKeyboardButton("➕ إضافة كورس", callback_data="admin:add_course")],
            [InlineKeyboardButton("➕ إضافة مادة", callback_data="admin:add_subject")],
            [
                InlineKeyboardButton("🔙 رجوع", callback_data="admin:panel"),
                InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="nav:home"),
            ],
        ]
    )


def admin_del_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🗑 حذف مرحلة دراسية", callback_data="admin:del_stage")],
            [InlineKeyboardButton("🗑 حذف كورس", callback_data="admin:del_course")],
            [InlineKeyboardButton("🗑 حذف مادة", callback_data="admin:del_subject")],
            [InlineKeyboardButton("🗑 حذف ملزمة", callback_data="admin:del_material")],
            [
                InlineKeyboardButton("🔙 رجوع", callback_data="admin:panel"),
                InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="nav:home"),
            ],
        ]
    )


def admin_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("❌ إلغاء", callback_data="admin:cancel")]]
    )


def admin_select_items_keyboard(
    items: list[dict[str, Any]],
    prefix: str,
    back_callback: str = "admin:panel",
    icon: str = "▪️",
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                f"{icon} {item.get('title') or item['name']}",
                callback_data=f"{prefix}:{item['id']}",
            )
        ]
        for item in items
    ]
    rows.append([InlineKeyboardButton("🔙 رجوع", callback_data=back_callback)])
    return InlineKeyboardMarkup(rows)
