from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, Message, InputMediaPhoto
from aiogram.utils.keyboard import InlineKeyboardBuilder
from datetime import datetime

from bot.database.models import get_engine, get_session_factory, init_db, User, Participation, Giveaway
from bot.database import db
from bot.integrations.max_platform import check_max_subscriptions

engine = get_engine()
session_factory = get_session_factory(engine)
init_db(engine)

giveaways_router = Router()


def get_session():
    return session_factory()


@giveaways_router.callback_query(F.data.startswith("participate_"))
async def cb_participate(callback: CallbackQuery, bot: Bot):
    """User clicks 'Participate' button in giveaway message."""
    giveaway_id = int(callback.data.split("_")[1])
    session = get_session()

    # Get giveaway
    giveaway = db.get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден", show_alert=True)
        session.close()
        return

    if giveaway.status not in ["scheduled", "active"]:
        await callback.answer("Розыгрыш уже завершен", show_alert=True)
        session.close()
        return

    # Check if already registered
    existing = session.query(Participation).filter(
        Participation.giveaway_id == giveaway_id,
        Participation.user_id == callback.from_user.id
    ).first()

    if existing:
        await callback.answer("Вы уже участвуете в этом розыгрыше!", show_alert=True)
        session.close()
        return

    # Check subscriptions
    channels_to_check = giveaway.channels_to_check or []
    is_subscribed = await check_all_subscriptions(
        bot, callback.from_user.id, channels_to_check
    )

    if not is_subscribed:
        await callback.answer(
            "❌ Вы не подписаны на все необходимые каналы",
            show_alert=True
        )
        session.close()
        return

    # Register participant
    participation = db.add_participant(
        session=session,
        giveaway_id=giveaway_id,
        user_id=callback.from_user.id,
        subscribed=True
    )

    # Update user stats
    db.update_user_stats(
        session=session,
        user_id=callback.from_user.id,
        participated=True,
        last_participation=datetime.now()
    )

    # Get participant count
    participants_count = session.query(Participation).filter(
        Participation.giveaway_id == giveaway_id,
        Participation.removed_by_admin == False
    ).count()

    session.close()
    await callback.answer("✅ Вы зарегистрированы на розыгрыш!")

    # Update button text in user's message
    builder = InlineKeyboardBuilder()
    builder.button(
        text="👇 Участвовать",
        callback_data=f"participate_{giveaway_id}"
    )
    builder.button(
        text=f"👥 Участвуют: {participants_count}",
        callback_data=f"check_count_{giveaway_id}"
    )
    builder.adjust(1, 1)
    try:
        await callback.message.edit_reply_markup(
            reply_markup=builder.as_markup()
        )
    except Exception:
        pass  # Button already has the same markup


async def check_all_subscriptions(bot: Bot, user_id: int,
                                   channels_to_check: list) -> bool:
    """Check all required subscriptions (Telegram and Max)."""
    if not channels_to_check:
        return True

    # Check Telegram channels
    telegram_channels = [
        ch for ch in channels_to_check 
        if isinstance(ch, int) or (isinstance(ch, str) and ch.startswith("-100"))
    ]
    
    for channel in telegram_channels:
        try:
            result = await bot.get_chat_member(
                chat_id=channel,
                user_id=user_id
            )
            if result.status in ["left", "kicked"]:
                return False
        except Exception as e:
            print(f"Error checking Telegram subscription for channel {channel}: {e}")

    # Check Max channels (placeholder - would need proper channel type detection)
    # max_channels = [...]  # Detect Max channels
    # if max_channels:
    #     return await check_max_subscriptions(user_id, max_channels)
    
    return True


@giveaways_router.callback_query(F.data.startswith("check_count_"))
async def cb_check_count(callback: CallbackQuery):
    """Show participant count when clicking 'Участвуют' button."""
    giveaway_id = int(callback.data.split("_")[1])
    session = get_session()

    participants_count = session.query(Participation).filter(
        Participation.giveaway_id == giveaway_id,
        Participation.removed_by_admin == False
    ).count()

    session.close()
    await callback.answer(f"👥 Участвуют: {participants_count}", show_alert=False)


@giveaways_router.callback_query(F.data.startswith("check_status_"))
async def cb_check_status(callback: CallbackQuery, bot: Bot):
    """Check if user meets all requirements for a giveaway."""
    giveaway_id = int(callback.data.split("_")[2])
    session = get_session()

    giveaway = db.get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден", show_alert=True)
        session.close()
        return

    # Check subscriptions
    channels_to_check = giveaway.channels_to_check or []
    is_subscribed = await check_all_subscriptions(
        bot, callback.from_user.id, channels_to_check
    )

    if is_subscribed:
        await callback.answer("✅ Вы выполняете все условия для участия!", show_alert=True)
    else:
        await callback.answer(
            "❌ Вы не выполняете все условия для участия",
            show_alert=True
        )

    session.close()
