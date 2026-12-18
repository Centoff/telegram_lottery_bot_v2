from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from datetime import datetime, timezone
import random
import asyncio

from bot.config.settings import settings
from bot.database.models import get_engine, get_session_factory, init_db, User, Participation, Winner, Giveaway, GiveawayStats
from bot.database import db
from bot.handlers.admin import create_main_keyboard
from bot.handlers.states import AdminStates

engine = get_engine()
session_factory = get_session_factory(engine)
init_db(engine)

giveaways_manage_router = Router()


def get_session():
    return session_factory()


@giveaways_manage_router.callback_query(F.data == "my_giveaways")
async def cb_my_giveaways(callback: CallbackQuery):
    session = get_session()
    giveaways = session.query(Giveaway).filter(
        Giveaway.created_by == callback.from_user.id
    ).order_by(Giveaway.created_at.desc()).all()

    text = "📋 <b>Мои розыгрыши:</b>\n\n"

    if not giveaways:
        text += "У вас пока нет розыгрышей"
    else:
        for g in giveaways[:20]:
            status_text = {
                "scheduled": "⏳ Запланирован",
                "active": "🟢 Активен",
                "completed": "✅ Завершен",
                "cancelled": "❌ Отменен"
            }.get(g.status, g.status)

            text += f"• <b>{g.title}</b>\n"
            text += f"  {status_text} | Победителей: {g.number_of_winners}\n"
            text += f"  Создан: {g.created_at.strftime('%d.%m.%Y')}\n"
            text += f"  [ID: {g.id}]\n\n"

    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Создать новый", callback_data="create_giveaway")
    for g in giveaways[:20]:
        if g.status in ["scheduled", "active"]:
            # Active/scheduled: show management button
            builder.button(
                text=f"⚙️ Управление «{g.title} - {g.id}»",
                callback_data=f"manage_giveaway_{g.id}"
            )
        else:
            # Completed/cancelled: show delete button
            builder.button(
                text=f"🗑️ Удалить «{g.title}»",
                callback_data=f"delete_giveaway_{g.id}"
            )
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await callback.answer()
    session.close()


@giveaways_manage_router.callback_query(F.data.startswith("manage_giveaway_"))
async def cb_manage_giveaway(callback: CallbackQuery):
    giveaway_id = int(callback.data.split("_")[2])
    session = get_session()

    giveaway = db.get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден", show_alert=True)
        session.close()
        return

    participants_count = session.query(Participation).filter(
        Participation.giveaway_id == giveaway_id,
        Participation.removed_by_admin == False
    ).count()

    status_text = {
        "scheduled": "⏳ Запланирован",
        "active": "🟢 Активен",
        "completed": "✅ Завершен",
        "cancelled": "❌ Отменен"
    }.get(giveaway.status, giveaway.status)

    text = f"⚙️ <b>Управление: {giveaway.title}</b>\n\n"
    text += f"Статус: {status_text}\n"
    text += f"Победителей: {giveaway.number_of_winners}\n"
    text += f"Участников: {participants_count}\n"
    text += f"Создан: {giveaway.created_at.strftime('%d.%m.%Y %H:%M')}\n"
    if giveaway.start_date:
        text += f"Начало: {giveaway.start_date.strftime('%d.%m.%Y %H:%M')}\n"
    if giveaway.end_date:
        text += f"Окончание: {giveaway.end_date.strftime('%d.%m.%Y %H:%M')}\n"

    builder = InlineKeyboardBuilder()
    builder.button(
        text=f"👥 Участники ({participants_count})",
        callback_data=f"view_participants_{giveaway_id}"
    )
    builder.button(
        text="📊 Статистика",
        callback_data=f"giveaway_stats_{giveaway_id}"
    )
    if giveaway.status in ["scheduled", "active"]:
        builder.button(
            text="🗑️ Удалить розыгрыш",
            callback_data=f"delete_giveaway_{giveaway_id}"
        )
    builder.button(text="⬅️ Назад", callback_data="my_giveaways")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await callback.answer()
    session.close()


@giveaways_manage_router.callback_query(F.data.startswith("view_participants_"))
async def cb_view_participants(callback: CallbackQuery, bot: Bot):
    giveaway_id = int(callback.data.split("_")[2])
    session = get_session()

    giveaway = db.get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден", show_alert=True)
        session.close()
        return

    participants = db.get_participants(session, giveaway_id)

    text = f"👥 <b>{giveaway.title}</b>\n\n"
    text += f"Участников: {len(participants)}\n\n"

    if participants:
        for p in participants[:50]:
            user = session.query(User).filter(User.telegram_id == p.user_id).first()
            if user:
                name = user.first_name or f"ID:{p.user_id}"
                if user.username:
                    name += f" (@{user.username})"
            else:
                name = f"ID:{p.user_id}"
            text += f"• {name}\n"

        if len(participants) > 50:
            text += f"\n...и еще {len(participants) - 50}"
    else:
        text += "Пока нет участников"

    builder = InlineKeyboardBuilder()
    builder.button(text="🗑️ Удалить участника", callback_data=f"remove_participant_{giveaway_id}")
    builder.button(text="📋 Управление", callback_data=f"manage_participants_{giveaway_id}")
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await callback.answer()
    session.close()


@giveaways_manage_router.callback_query(F.data.startswith("manage_participants_"))
async def cb_manage_participants(callback: CallbackQuery, state: FSMContext):
    giveaway_id = int(callback.data.split("_")[2])
    session = get_session()

    giveaway = db.get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден", show_alert=True)
        session.close()
        return

    participants = db.get_participants(session, giveaway_id)

    if not participants:
        await callback.answer("Нет участников для управления", show_alert=True)
        session.close()
        return

    await state.update_data(giveaway_id=giveaway_id)
    await state.set_state(AdminStates.manage_participants_select)
    session.close()

    await _show_participant_selection(callback, giveaway_id)
    await callback.answer()


async def _show_participant_selection(callback: CallbackQuery, giveaway_id: int):
    session = get_session()
    participants = db.get_participants(session, giveaway_id)

    text = f"🗑️ <b>Удаление участников</b>\n\n"
    text += f"Выберите участников для удаления:\n\n"

    if not participants:
        text += "Список пуст"
        builder = InlineKeyboardBuilder()
        builder.button(text="⬅️ Назад", callback_data=f"view_participants_{giveaway_id}")
        await callback.message.edit_text(text, reply_markup=builder.as_markup())
        session.close()
        return

    builder = InlineKeyboardBuilder()
    for p in participants[:100]:
        user = session.query(User).filter(User.telegram_id == p.user_id).first()
        if user:
            name = user.first_name or f"ID:{p.user_id}"
            if user.username:
                name += f" (@{user.username})"
        else:
            name = f"ID:{p.user_id}"
        builder.button(
            text=f"✅ {name}",
            callback_data=f"toggle_select_{giveaway_id}_{p.user_id}"
        )

    builder.button(text="🗑️ Удалить выбранных", callback_data=f"bulk_delete_{giveaway_id}")
    builder.button(text="🗑️ Удалить всех", callback_data=f"delete_all_{giveaway_id}")
    builder.button(text="⬅️ Назад", callback_data=f"view_participants_{giveaway_id}")

    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    session.close()


@giveaways_manage_router.callback_query(F.data.startswith("toggle_select_"))
async def cb_toggle_select(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    giveaway_id = int(parts[2])
    user_id = int(parts[3])

    data = await state.get_data()
    selected = set(data.get("selected_users", []))

    if user_id in selected:
        selected.discard(user_id)
    else:
        selected.add(user_id)

    await state.update_data(selected_users=list(selected))

    count = len(selected)
    if count > 0:
        await callback.answer(f"Выбрано участников: {count}", show_alert=True)
    else:
        await callback.answer("Участники сняты", show_alert=True)


@giveaways_manage_router.callback_query(F.data.startswith("bulk_delete_"))
async def cb_bulk_delete(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    giveaway_id = int(parts[2])

    data = await state.get_data()
    selected = data.get("selected_users", [])

    if not selected:
        await callback.answer("Выберите участников для удаления", show_alert=True)
        return

    session = get_session()
    removed = 0
    for user_id in selected:
        db.remove_participant(session, giveaway_id, user_id)
        removed += 1
    session.commit()
    session.close()

    await state.clear()
    await callback.answer(f"Удалено: {removed}", show_alert=True)
    await _show_participant_selection(callback, giveaway_id)


@giveaways_manage_router.callback_query(F.data.startswith("delete_all_"))
async def cb_delete_all(callback: CallbackQuery, state: FSMContext):
    giveaway_id = int(callback.data.split("_")[2])
    session = get_session()

    giveaway = db.get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден", show_alert=True)
        session.close()
        return

    participants = db.get_participants(session, giveaway_id)

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да, удалить всех", callback_data=f"confirm_delete_all_{giveaway_id}")
    builder.button(text="❌ Отмена", callback_data=f"manage_participants_{giveaway_id}")
    builder.adjust(1)

    await callback.message.edit_text(
        f"⚠️ Удалить <b>всех</b> участников ({len(participants)})?\n\n"
        "Это действие нельзя отменить.",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@giveaways_manage_router.callback_query(F.data.startswith("confirm_delete_all_"))
async def cb_confirm_delete_all(callback: CallbackQuery, state: FSMContext):
    giveaway_id = int(callback.data.split("_")[2])
    session = get_session()

    giveaway = db.get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден", show_alert=True)
        session.close()
        return

    session.query(Participation).filter(
        Participation.giveaway_id == giveaway_id
    ).delete()
    session.commit()
    session.close()

    await state.clear()
    await callback.answer("Все участники удалены", show_alert=True)
    await _show_participant_selection(callback, giveaway_id)


@giveaways_manage_router.callback_query(F.data.startswith("remove_participant_"))
async def cb_remove_participant(callback: CallbackQuery):
    giveaway_id = int(callback.data.split("_")[2])
    session = get_session()
    participants = db.get_participants(session, giveaway_id)

    if not participants:
        await callback.answer("Нет участников для удаления", show_alert=True)
        session.close()
        return

    text = "🗑️ Выберите участника:\n\n"
    builder = InlineKeyboardBuilder()

    for p in participants:
        user = session.query(User).filter(User.telegram_id == p.user_id).first()
        if user:
            name = user.first_name or f"ID:{p.user_id}"
            if user.username:
                name += f" (@{user.username})"
        else:
            name = f"ID:{p.user_id}"
        builder.button(
            text=name,
            callback_data=f"remove_user_{giveaway_id}_{p.user_id}"
        )

    builder.button(text="⬅️ Назад", callback_data=f"view_participants_{giveaway_id}")

    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await callback.answer()
    session.close()


@giveaways_manage_router.callback_query(F.data.startswith("remove_user_"))
async def cb_remove_user(callback: CallbackQuery, bot: Bot):
    parts = callback.data.split("_")
    giveaway_id = int(parts[2])
    user_id_to_remove = int(parts[3])

    session = get_session()
    db.remove_participant(session, giveaway_id, user_id_to_remove)
    session.commit()
    session.close()

    await callback.answer("✅ Участник удалён")
    await cb_view_participants(callback, bot)


@giveaways_manage_router.callback_query(F.data.startswith("giveaway_stats_"))
async def cb_giveaway_stats(callback: CallbackQuery):
    giveaway_id = int(callback.data.split("_")[2])
    session = get_session()

    giveaway = db.get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден", show_alert=True)
        session.close()
        return

    participants = db.get_participants(session, giveaway_id)
    winners = session.query(Winner).filter(Winner.giveaway_id == giveaway_id).all()

    text = f"📊 <b>{giveaway.title}</b>\n\n"
    text += f"Зарегистрировано: {len(participants)}\n"
    text += f"Победителей: {len(winners)}\n"
    text += f"Статус: {giveaway.status}\n"
    text += f"Создан: {giveaway.created_at.strftime('%d.%m.%Y %H:%M')}"

    if winners:
        text += "\n\n🏆 <b>Победители:</b>\n"
        for w in winners:
            user = session.query(User).filter(User.telegram_id == w.user_id).first()
            if user:
                name = user.first_name or f"ID:{w.user_id}"
                if user.username:
                    name += f" (@{user.username})"
            else:
                name = f"ID:{w.user_id}"
            
            prize_display = w.prize or "Не указан"

            text += f"   • {w.place} место: {name} - {prize_display}\n"

    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")

    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await callback.answer()
    session.close()


@giveaways_manage_router.callback_query(F.data.startswith("delete_giveaway_"))
async def cb_delete_giveaway(callback: CallbackQuery):
    giveaway_id = int(callback.data.split("_")[2])
    session = get_session()

    giveaway = db.get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден", show_alert=True)
        session.close()
        return

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да, удалить", callback_data=f"confirm_delete_{giveaway_id}")
    builder.button(text="❌ Отмена", callback_data="back_to_menu")
    builder.adjust(1)

    await callback.message.edit_text(
        f"⚠️ Удалить розыгрыш «{giveaway.title}»?\n\n"
        "Это действие нельзя отменить.",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@giveaways_manage_router.callback_query(F.data.startswith("confirm_delete_"))
async def cb_confirm_delete(callback: CallbackQuery, bot: Bot):
    giveaway_id = int(callback.data.split("_")[2])
    session = get_session()

    giveaway = db.get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден", show_alert=True)
        session.close()
        return

    # Delete posted messages from channels
    if giveaway.message_ids and giveaway.channels_to_post:
        for channel_id, msg_id in zip(giveaway.channels_to_post, giveaway.message_ids):
            try:
                await bot.delete_message(chat_id=channel_id, message_id=msg_id)
                print(f"Deleted message {msg_id} from channel {channel_id}")
            except Exception as e:
                print(f"Error deleting message {msg_id} from channel {channel_id}: {e}")

    session.query(Participation).filter(
        Participation.giveaway_id == giveaway_id
    ).delete()
    session.query(Winner).filter(
        Winner.giveaway_id == giveaway_id
    ).delete()
    session.query(GiveawayStats).filter(
        GiveawayStats.giveaway_id == giveaway_id
    ).delete()
    session.delete(giveaway)
    session.commit()
    session.close()

    await callback.message.edit_text(
        "🗑️ Розыгрыш удалён",
        reply_markup=InlineKeyboardBuilder().button(
            text="⬅️ Назад к списку", callback_data="my_giveaways"
        ).as_markup()
    )
    await callback.answer()


@giveaways_manage_router.callback_query(F.data == "stats")
async def cb_stats(callback: CallbackQuery):
    session = get_session()

    total_giveaways = session.query(Giveaway).count()
    total_users = session.query(User).count()
    total_admins = session.query(db.Admin).count()

    text = f"📊 <b>Общая статистика:</b>\n\n"
    text += f"Розыгрышей: {total_giveaways}\n"
    text += f"Пользователей: {total_users}\n"
    text += f"Администраторов: {total_admins}\n"

    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")

    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await callback.answer()
    session.close()


@giveaways_manage_router.callback_query(F.data == "admins")
async def cb_admins(callback: CallbackQuery):
    session = get_session()
    admins = db.get_admins(session)

    text = "👨‍💼 <b>Администраторы:</b>\n\n"

    if not admins:
        text += "Нет дополнительных администраторов"
    else:
        for a in admins:
            name = a.first_name or f"ID:{a.telegram_id}"
            if a.username:
                name += f" (@{a.username})"
            text += f"• {name}\n"

    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Добавить админа", callback_data="add_admin")
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await callback.answer()
    session.close()


@giveaways_manage_router.callback_query(F.data == "add_admin")
async def cb_add_admin_request(callback: CallbackQuery):
    await callback.message.edit_text(
        "➕ Введите Telegram ID пользователя:\n\n"
        "Формат: числовой ID (например, 123456789)\n\n"
        "Узнайте ID через @userinfobot",
        reply_markup=create_main_keyboard().as_markup()
    )
    await callback.answer()


@giveaways_manage_router.callback_query(F.data == "settings")
async def cb_settings(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")

    await callback.message.edit_text(
        "⚙️ <b>Настройки</b>\n\n"
        "В разработке",
        reply_markup=builder.as_markup()
    )
    await callback.answer()
