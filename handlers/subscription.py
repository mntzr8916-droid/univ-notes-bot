"""Mandatory channel subscription check helper and callback handler."""

import logging
from telegram import Update
from telegram.constants import ChatMemberStatus
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from config import Config
from handlers.keyboards import main_menu_keyboard, subscription_keyboard

logger = logging.getLogger(__name__)

_SUBSCRIBED_STATUSES = {
    ChatMemberStatus.MEMBER,
    ChatMemberStatus.ADMINISTRATOR,
    ChatMemberStatus.OWNER,
    "creator",
    "administrator",
    "member",
}


async def is_user_subscribed(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> bool:
    """Return True if force-sub is disabled, user is admin, or user is subscribed."""
    config: Config = context.bot_data["config"]
    user = update.effective_user
    if not user:
        return False

    if not config.force_sub_enabled or not config.force_sub_channel:
        return True

    if user.id in config.admin_ids:
        return True

    try:
        member = await context.bot.get_chat_member(
            chat_id=config.force_sub_channel, user_id=user.id
        )
        return member.status in _SUBSCRIBED_STATUSES
    except TelegramError as exc:
        logger.warning(
            "Failed to check subscription for user %s in %s: %s",
            user.id,
            config.force_sub_channel,
            exc,
        )
        return False


async def ensure_subscribed(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> bool:
    """Check subscription and send a prompt if the user is not subscribed."""
    if await is_user_subscribed(update, context):
        return True

    config: Config = context.bot_data["config"]
    channel_display = config.force_sub_channel
    text = (
        "⚠️ عذراً، يجب عليك الاشتراك في قناة البوت أولاً لتتمكن من استخدامه.\n\n"
        f"📢 القناة: {channel_display}\n"
        "اشترك ثم اضغط على زر «✅ تحققت من الاشتراك»."
    )
    markup = subscription_keyboard(config.channel_invite_url)

    if update.callback_query:
        await update.callback_query.answer(
            "يجب الاشتراك في القناة أولاً!", show_alert=True
        )
        if update.callback_query.message:
            await update.callback_query.message.reply_text(
                text, reply_markup=markup
            )
    elif update.message:
        await update.message.reply_text(text, reply_markup=markup)

    return False


async def check_sub_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle 'تحققت من الاشتراك' button press."""
    query = update.callback_query
    if not query:
        return

    if await is_user_subscribed(update, context):
        await query.answer("شكراً لاشتراكك! تم تفعيل البوت ✅", show_alert=True)
        config: Config = context.bot_data["config"]
        user = update.effective_user
        is_admin = bool(user and user.id in config.admin_ids)
        await query.edit_message_text(
            "أهلاً بك في بوت الملازم الجامعية 🎓\n"
            "يمكنك تصفح المراحل الدراسية أو إرسال اسم المادة/المحاضرة للبحث السريع.",
            reply_markup=main_menu_keyboard(is_admin=is_admin),
        )
    else:
        await query.answer(
            "❌ لم يتم العثور على اشتراكك بعد. اشترك في القناة ثم حاول مجدداً.",
            show_alert=True,
        )
