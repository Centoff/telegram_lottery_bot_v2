from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, FSInputFile, InputMediaPhoto, InputMedia
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from datetime import datetime, timezone
import os

from bot.config.settings import settings
from bot.database.models import get_engine, get_session_factory, init_db, Giveaway, Channel
from bot.database import db
from bot.handlers.states import AdminStates
from bot.storage import storage
from aiogram.fsm.storage.base import StorageKey

engine = get_engine()
session_factory = get_session_factory(engine)
init_db(engine)

admin_router = Router()


def get_session():
    return session_factory()


def create_main_keyboard() -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Создать розыгрыш", callback_data="create_giveaway")
    builder.button(text="📋 Мои розыгрыши", callback_data="my_giveaways")
    builder.button(text="📢 Управление каналами", callback_data="manage_channels")
    builder.button(text="📊 Общая статистика", callback_data="stats")
    builder.button(text="👨‍💼 Администраторы", callback_data="admins")
    builder.adjust(1)
    return builder


def create_back_keyboard() -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ В главное меню", callback_data="back_to_menu")
    return builder


def create_giveaway_menu_keyboard(giveaway_id: int) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="✏️ Редактировать", callback_data=f"edit_giveaway_{giveaway_id}")
    builder.button(text="👥 Участники", callback_data=f"view_participants_{giveaway_id}")
    builder.button(text="📊 Статистика", callback_data=f"giveaway_stats_{giveaway_id}")
    builder.button(text="🗑️ Удалить", callback_data=f"delete_giveaway_{giveaway_id}")
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    builder.adjust(1)
    return builder


@admin_router.message(Command("admin"))
async def cmd_admin(message: Message):
    session = get_session()
    if not db.is_admin(session, message.from_user.id):
        await message.answer(
            "❌ У вас нет доступа к панели администратора.",
            reply_markup=create_back_keyboard().as_markup()
        )
        session.close()
        return

    builder = create_main_keyboard()
    await message.answer(
        "🎉 <b>Панель администратора</b>\n\n"
        "Выберите действие:",
        reply_markup=builder.as_markup()
    )
    session.close()


@admin_router.callback_query(F.data == "back_to_menu")
async def cb_back_to_menu(callback: CallbackQuery):
    builder = create_main_keyboard()
    await callback.message.edit_text(
        "🎉 <b>Панель администратора</b>\n\n"
        "Выберите действие:",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@admin_router.callback_query(F.data == "create_giveaway")
async def cb_create_giveaway(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    # Manually clear the file storage to ensure data is really cleared
    key = StorageKey(
        bot_id=callback.bot.id,
        chat_id=callback.message.chat.id,
        user_id=callback.from_user.id
    )
    await storage.clear_data(key)
    await callback.message.edit_text(
        "📝 <b>Создание розыгрыша</b>\n\n"
        "Шаг 1 из 8: Введите название розыгрыша:",
        reply_markup=create_back_keyboard().as_markup()
    )
    await state.set_state(AdminStates.giveaway_title)
    await callback.answer()


@admin_router.message(AdminStates.giveaway_title)
async def proc_giveaway_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text)
    await message.answer(
        "Шаг 2 из 8: Введите описание розыгрыша (можно кратко):\n\n"
        "Отправьте пустое сообщение для пропуска.",
        reply_markup=create_back_keyboard().as_markup()
    )
    await state.set_state(AdminStates.giveaway_description)


@admin_router.message(AdminStates.giveaway_description)
async def proc_giveaway_description(message: Message, state: FSMContext):
    await state.update_data(description=message.text if message.text.strip() else "")
    await state.set_state(AdminStates.giveaway_winners)
    await message.answer(
        "Шаг 3 из 8: Введите количество победителей:\n\n"
        "Например: 3",
        reply_markup=create_back_keyboard().as_markup()
    )


@admin_router.message(AdminStates.giveaway_winners)
async def proc_giveaway_winners(message: Message, state: FSMContext):
    try:
        num_winners = int(message.text)
        if num_winners < 1 or num_winners > 100:
            raise ValueError
    except ValueError:
        await message.answer(
            "❌ Введите число от 1 до 100:\n\n"
            "Например: 3",
            reply_markup=create_back_keyboard().as_markup()
        )
        return

    await state.update_data(number_of_winners=num_winners)
    await state.set_state(AdminStates.giveaway_prizes)
    await message.answer(
        "Шаг 4 из 8: Введите призы для каждого места.\n\n"
        "Формат: номер_места - приз\n"
        "Каждый приз с новой строки:\n\n"
        "1 - iPhone 15 Pro\n"
        "2 - AirPods Pro\n"
        "3 - Чехол",
        reply_markup=create_back_keyboard().as_markup()
    )


@admin_router.message(AdminStates.giveaway_prizes)
async def proc_giveaway_prizes(message: Message, state: FSMContext):
    prizes_text = message.text.strip()
    prizes = []
    winner_prizes = {}
    prize_quantities = {}

    for line in prizes_text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if " - " in line:
            parts = line.split(" - ", 1)
            try:
                place = int(parts[0].strip())
                prize_info = parts[1].strip()

                # Parse "Prize Name - 3шт." format
                quantity = 1
                if " - " in prize_info and "шт" in prize_info:
                    prize_parts = prize_info.rsplit(" - ", 1)
                    prize_name = prize_parts[0].strip()
                    qty_text = prize_parts[1].strip().lower()
                    # Extract number from "3шт." or "3 шт."
                    qty_num = ""
                    for ch in qty_text:
                        if ch.isdigit():
                            qty_num += ch
                        else:
                            break
                    if qty_num:
                        quantity = int(qty_num)
                else:
                    prize_name = prize_info

                # Expand prizes with quantity > 1 into multiple places
                for q in range(quantity):
                    expanded_place = place + q
                    prizes.append({
                        "place": expanded_place,
                        "prize": prize_name,
                        "quantity": 1
                    })
                    winner_prizes[expanded_place] = prize_name
                    prize_quantities[expanded_place] = 1
            except (ValueError, IndexError):
                continue

    if not prizes:
        await message.answer(
            "❌ Неверный формат. Используйте: номер - приз [количество]\n\n"
            "Примеры:\n"
            "1 - Календарь - 3шт.\n"
            "2 - Рулетка - 3шт.\n"
            "Или просто:\n"
            "1 - iPhone 15",
            reply_markup=create_back_keyboard().as_markup()
        )
        return

    await state.update_data(
        prizes=prizes,
        winner_prizes=winner_prizes,
        prize_quantities=prize_quantities
    )
    await state.set_state(AdminStates.giveaway_start_date)
    await message.answer(
        "Шаг 5 из 8: Введите дату и время начала розыгрыша.\n\n"
        "Формат: ГГГГ-ММ-ДД ЧЧ:ММ\n"
        "Например: 2025-12-31 18:00",
        reply_markup=create_back_keyboard().as_markup()
    )


@admin_router.message(AdminStates.giveaway_start_date)
async def proc_giveaway_start_date(message: Message, state: FSMContext):
    try:
        start_date = datetime.strptime(message.text, "%Y-%m-%d %H:%M")
    except ValueError:
        await message.answer(
            "❌ Неверный формат. Используйте: ГГГГ-ММ-ДД ЧЧ:ММ\n\n"
            "Например: 2025-12-31 18:00",
            reply_markup=create_back_keyboard().as_markup()
        )
        return

    await state.update_data(start_date=start_date)
    await state.set_state(AdminStates.giveaway_end_date)
    await message.answer(
        "Шаг 6 из 8: Введите дату и время окончания розыгрыша.\n\n"
        "Формат: ГГГГ-ММ-ДД ЧЧ:ММ\n"
        "Например: 2026-01-01 18:00",
        reply_markup=create_back_keyboard().as_markup()
    )


@admin_router.message(AdminStates.giveaway_end_date)
async def proc_giveaway_end_date(message: Message, state: FSMContext):
    try:
        end_date = datetime.strptime(message.text, "%Y-%m-%d %H:%M")
    except ValueError:
        await message.answer(
            "❌ Неверный формат даты.",
            reply_markup=create_back_keyboard().as_markup()
        )
        return

    data = await state.get_data()
    if end_date <= data["start_date"]:
        await message.answer(
            "❌ Дата окончания должна быть позже даты начала.",
            reply_markup=create_back_keyboard().as_markup()
        )
        return

    await state.update_data(end_date=end_date)
    await _show_channel_selection_for_giveaway(message, state, "post")


async def _show_channel_selection_for_giveaway(message: Message, state: FSMContext, step: str):
    """Show channel selection from DB for giveaway creation."""
    session = get_session()
    channels = session.query(Channel).all()
    session.close()

    if not channels:
        await message.answer(
            "⚠️ Каналов пока нет в базе.\n\n"
            "Добавьте каналы через «Управление каналами» в главном меню,\n"
            "либо введите ID вручную.",
            reply_markup=(
                InlineKeyboardBuilder()
                .button(text="➕ Добавить канал", callback_data="add_channel")
                .button(text="✏️ Ввести вручную", callback_data=f"manual_channels_{step}")
                .adjust(1)
                .as_markup()
            )
        )
        return

    data = await state.get_data()
    selected_key = f"selected_channels_{step}"
    selected = set(data.get(selected_key, []))
    selected_count = len(selected)

    text = f"📋 <b>Выберите каналы для {step}:</b>\n\n"
    text += f"Нажмите на канал для выбора (выбрано: {selected_count})\n\n"

    builder = InlineKeyboardBuilder()
    for ch in channels:
        if ch.channel_id in selected:
            builder.button(
                text=f"✅ {ch.title} - Выбран",
                callback_data=f"toggle_channel_{step}_{ch.channel_id}"
            )
        else:
            builder.button(
                text=f"⬜ {ch.title}",
                callback_data=f"toggle_channel_{step}_{ch.channel_id}"
            )

    builder.button(text="✅ Выбрать все", callback_data=f"select_all_channels_{step}")
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    builder.adjust(1)

    await message.answer(text, reply_markup=builder.as_markup())


@admin_router.callback_query(F.data.startswith("toggle_channel_post_"))
async def cb_toggle_channel_post(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    chat_id = int(parts[3])

    data = await state.get_data()
    selected = set(data.get("selected_channels_post", []))

    if chat_id in selected:
        selected.discard(chat_id)
        action = "снят"
    else:
        selected.add(chat_id)
        action = "выбран"

    await state.update_data(selected_channels_post=list(selected))

    count = len(selected)
    await callback.answer(f"Канал {action}. Всего: {count}", show_alert=True)
    
    # Rebuild the full keyboard with updated button texts
    session = get_session()
    channels = session.query(Channel).all()
    session.close()

    text = f"📋 <b>Выберите каналы для публикации:</b>\n\n"
    text += f"Нажмите на канал для выбора (выбрано: {count})\n\n"

    builder = InlineKeyboardBuilder()
    for ch in channels:
        if ch.channel_id in selected:
            builder.button(
                text=f"✅ {ch.title} - Выбран",
                callback_data=f"toggle_channel_post_{ch.channel_id}"
            )
        else:
            builder.button(
                text=f"⬜ {ch.title}",
                callback_data=f"toggle_channel_post_{ch.channel_id}"
            )

    builder.button(text="✅ Выбрать все", callback_data="select_all_channels_post")
    builder.button(text="➡️ Далее", callback_data="confirm_channels_post")
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup())


@admin_router.callback_query(F.data == "select_all_channels_post")
async def cb_select_all_channels_post(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    session = get_session()
    channels = session.query(Channel).all()
    session.close()

    chat_ids = [ch.channel_id for ch in channels]
    await state.update_data(selected_channels_post=chat_ids)

    count = len(chat_ids)
    await callback.answer(f"Выбрано: {count}", show_alert=True)

    # Rebuild the full keyboard with all selected
    text = f"📋 <b>Выберите каналы для публикации:</b>\n\n"
    text += f"Нажмите на канал для выбора (выбрано: {count})\n\n"

    builder = InlineKeyboardBuilder()
    for ch in channels:
        builder.button(
            text=f"✅ {ch.title} - Выбран",
            callback_data=f"toggle_channel_post_{ch.channel_id}"
        )

    builder.button(text="✅ Выбрать все", callback_data="select_all_channels_post")
    builder.button(text="➡️ Далее", callback_data="confirm_channels_post")
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup())


@admin_router.callback_query(F.data == "confirm_channels_post")
async def cb_confirm_channels_post(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected = data.get("selected_channels_post", [])

    if not selected:
        await callback.answer("Выберите хотя бы один канал", show_alert=True)
        return

    await state.update_data(channels_to_post=selected)

    # Now show channel selection for check step
    await _show_channel_selection_for_giveaway(callback.message, state, "check")
    await callback.answer()


@admin_router.callback_query(F.data == "manual_channels_post")
async def cb_manual_channels_post(callback: CallbackQuery):
    await callback.message.edit_text(
        "Введите ID каналов для публикации.\n\n"
        "Через запятую, без пробелов:\n"
        "@channel1,-1001234567890\n\n"
        "Отправьте пустое сообщение для отмены.",
        reply_markup=create_back_keyboard().as_markup()
    )
    await callback.answer()


@admin_router.callback_query(F.data.startswith("toggle_channel_check_"))
async def cb_toggle_channel_check(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    chat_id = int(parts[3])

    data = await state.get_data()
    selected = set(data.get("selected_channels_check", []))

    if chat_id in selected:
        selected.discard(chat_id)
        action = "снят"
    else:
        selected.add(chat_id)
        action = "выбран"

    await state.update_data(selected_channels_check=list(selected))

    count = len(selected)
    await callback.answer(f"Канал {action}. Всего: {count}", show_alert=True)
    
    # Rebuild the full keyboard with updated button texts
    session = get_session()
    channels = session.query(Channel).all()
    session.close()

    text = f"📋 <b>Выберите каналы для проверки подписок:</b>\n\n"
    text += f"Нажмите на канал для выбора (выбрано: {count})\n\n"

    builder = InlineKeyboardBuilder()
    for ch in channels:
        if ch.channel_id in selected:
            builder.button(
                text=f"✅ {ch.title} - Выбран",
                callback_data=f"toggle_channel_check_{ch.channel_id}"
            )
        else:
            builder.button(
                text=f"⬜ {ch.title}",
                callback_data=f"toggle_channel_check_{ch.channel_id}"
            )

    builder.button(text="✅ Выбрать все", callback_data="select_all_channels_check")
    builder.button(text="➡️ Далее", callback_data="confirm_channels_check")
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup())


@admin_router.callback_query(F.data == "select_all_channels_check")
async def cb_select_all_channels_check(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    session = get_session()
    channels = session.query(Channel).all()
    session.close()

    chat_ids = [ch.channel_id for ch in channels]
    await state.update_data(selected_channels_check=chat_ids)

    count = len(chat_ids)
    await callback.answer(f"Выбрано: {count}", show_alert=True)

    # Rebuild the full keyboard with all selected
    text = f"📋 <b>Выберите каналы для проверки подписок:</b>\n\n"
    text += f"Нажмите на канал для выбора (выбрано: {count})\n\n"

    builder = InlineKeyboardBuilder()
    for ch in channels:
        builder.button(
            text=f"✅ {ch.title} - Выбран",
            callback_data=f"toggle_channel_check_{ch.channel_id}"
        )

    builder.button(text="✅ Выбрать все", callback_data="select_all_channels_check")
    builder.button(text="➡️ Далее", callback_data="confirm_channels_check")
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup())


@admin_router.callback_query(F.data == "confirm_channels_check")
async def cb_confirm_channels_check(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected = data.get("selected_channels_check", [])

    await state.update_data(channels_to_check=selected)
    await state.set_state(AdminStates.giveaway_photos)

    await callback.message.edit_text(
        "Теперь отправьте фотографии призов (1-4 штуки).\n\n"
        "Или отправьте пустое сообщение, если фотографий нет.",
        reply_markup=create_back_keyboard().as_markup()
    )
    await callback.answer()


@admin_router.callback_query(F.data == "manual_channels_check")
async def cb_manual_channels_check(callback: CallbackQuery):
    await state.set_state(AdminStates.giveaway_channels_to_check)
    await callback.message.edit_text(
        "Введите ID каналов для проверки подписок.\n\n"
        "Через запятую, без пробелов:\n"
        "@channel1,-1001234567890\n\n"
        "Отправьте пустое сообщение для пропуска.",
        reply_markup=create_back_keyboard().as_markup()
    )
    await callback.answer()


@admin_router.callback_query(F.data == "add_new_channel_post")
async def cb_add_new_channel_post(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "Введите ID нового канала:\n\n"
        "Формат: -1001234567890 или @channelname\n\n"
        "Бот проверит, является ли он участником этого канала.",
        reply_markup=create_back_keyboard().as_markup()
    )
    await state.set_state(AdminStates.add_new_channel_post)
    await callback.answer()


@admin_router.message(AdminStates.add_new_channel_post)
async def proc_add_new_channel_post(message: Message, state: FSMContext, bot: Bot):
    raw = message.text.strip().lstrip("@")
    
    # Smart parsing: keep -100 prefix for channels
    chat_id = _parse_channel_id(raw)
    if chat_id is None:
        await message.answer(
            "❌ Неверный формат. Введите числовой ID канала.\n\n"
            "Пример: -1001234567890",
            reply_markup=create_back_keyboard().as_markup()
        )
        return
    
    # Verify bot is member
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
        if member.status in ["member", "administrator", "creator"]:
            # Add to state
            data = await state.get_data()
            admin_chats = data.get("admin_chats", [])
            
            # Check if already exists
            exists = any(c["id"] == chat_id for c in admin_chats)
            if not exists:
                admin_chats.append({
                    "id": chat_id,
                    "title": f"ID:{chat_id}",
                    "type": "channel"
                })
                await state.update_data(admin_chats=admin_chats)
            
            selectable_chats = [
                c for c in admin_chats 
                if c["type"] in ["channel", "supergroup", "group"]
            ]
            await _show_channel_selection_for_message(message, selectable_chats, 0, bot)
            
            await message.answer(
                f"✅ Канал {chat_id} добавлен в список!",
                reply_markup=create_back_keyboard().as_markup()
            )
        else:
            await message.answer(
                f"❌ Бот не является участником канала {chat_id}",
                reply_markup=create_back_keyboard().as_markup()
            )
    except Exception as e:
        await message.answer(
            f"❌ Ошибка проверки канала: {e}",
            reply_markup=create_back_keyboard().as_markup()
        )


async def _show_channel_selection_for_message(message: Message, chats: list, offset: int, bot: Bot):
    """Show channel selection for message-based callbacks (add new channel flow)."""
    from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
    
    batch = chats[offset:offset + 50]
    
    text = "📋 <b>Выберите каналы для публикации:</b>\n\n"
    text += f"Нажмите на канал для выбора\n\n"
    
    for chat in batch:
        text += f"• {chat['title']}\n"
    
    if offset + 50 < len(chats):
        text += f"\n...и ещё {len(chats) - offset - 50}"
    
    builder = InlineKeyboardBuilder()
    for chat in batch:
        builder.button(
            text=f"✅ {chat['title']}",
            callback_data=f"toggle_channel_post_{chat['id']}"
        )
    
    builder.button(text="✅ Выбрать все", callback_data="select_all_channels_post")
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    
    if offset > 0:
        builder.button(text="⬅️ Предыдущие", callback_data=f"channels_post_prev_{offset - 50}")
    if offset + 50 < len(chats):
        builder.button(text="➡️ Следующие", callback_data=f"channels_post_next_{offset + 50}")
    
    builder.adjust(1)
    
    await message.answer(text, reply_markup=builder.as_markup())


@admin_router.callback_query(F.data.startswith("channels_post_prev_"))
async def cb_channels_post_prev(callback: CallbackQuery):
    parts = callback.data.split("_")
    offset = int(parts[3])
    
    data = await state.get_data()
    chats = data.get("admin_chats", [])
    selectable_chats = [
        c for c in chats 
        if c["type"] in ["channel", "supergroup", "group"]
    ]
    
    await _show_channel_selection(callback, selectable_chats, max(0, offset), 50)
    await callback.answer()


@admin_router.callback_query(F.data.startswith("channels_post_next_"))
async def cb_channels_post_next(callback: CallbackQuery):
    parts = callback.data.split("_")
    offset = int(parts[3])
    
    data = await state.get_data()
    chats = data.get("admin_chats", [])
    selectable_chats = [
        c for c in chats 
        if c["type"] in ["channel", "supergroup", "group"]
    ]
    
    await _show_channel_selection(callback, selectable_chats, offset, 50)
    await callback.answer()


def _parse_channel_id(raw: str) -> int | None:
    """Parse channel ID from user input, preserving -100 prefix for channels.
    
    Telegram channel IDs must start with -100 for the API.
    """
    raw = raw.strip()
    if not raw:
        return None
    
    # Handle @username format
    if raw.startswith("@"):
        return None  # Can't resolve username to ID without API call
    
    # Handle -100 prefix (standard channel format)
    if raw.startswith("-100"):
        try:
            return int(raw)
        except ValueError:
            return None
    
    # Handle -1000... format (large channel IDs)
    if raw.startswith("-10") and len(raw) >= 5:
        try:
            return int(raw)
        except ValueError:
            return None
    
    # Handle plain negative numbers (groups)
    if raw.startswith("-"):
        try:
            return int(raw)
        except ValueError:
            return None
    
    # Handle positive numbers - assume it's a channel without -100 prefix
    try:
        num = int(raw)
        if num > 0:
            # Convert to channel format by prepending -100
            return -1000000000000 + num
    except ValueError:
        pass
    
    return None


async def _get_admin_chats(bot: Bot) -> list[dict]:
    """Get all chats where bot is a member, by checking known channels from DB."""
    session = get_session()
    admin_chats = []
    seen_ids = set()

    def normalize_channel(ch) -> tuple:
        """Normalize channel to (int_id, title)."""
        if isinstance(ch, int):
            # Ensure channel format
            if ch > 0:
                ch = -1000000000000 + ch
            return (ch, str(ch))
        # String like @channel or -100...
        return (None, str(ch).lstrip("@"))

    try:
        # Collect all known channel IDs from giveaways
        all_giveaways = session.query(Giveaway).all()
        raw_channels = set()
        for g in all_giveaways:
            for ch in (g.channels_to_post or []):
                chat_id, title = normalize_channel(ch)
                if chat_id:
                    raw_channels.add((chat_id, title))
            for ch in (g.channels_to_check or []):
                chat_id, title = normalize_channel(ch)
                if chat_id:
                    raw_channels.add((chat_id, title))

        # Verify bot is actually a member of each channel
        for chat_id, title in raw_channels:
            if chat_id in seen_ids:
                continue
            try:
                member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
                if member.status in ["member", "administrator", "creator"]:
                    seen_ids.add(chat_id)
                    admin_chats.append({
                        "id": chat_id,
                        "title": title,
                        "type": "channel"
                    })
            except Exception as e:
                print(f"[{datetime.now()}] Bot is not a member of channel {chat_id}: {e}")
    except Exception as e:
        print(f"[{datetime.now()}] Error loading channels from DB: {e}")
    finally:
        session.close()

    return admin_chats


@admin_router.message(AdminStates.giveaway_photos)
async def proc_giveaway_photos(message: Message, state: FSMContext):
    data = await state.get_data()
    photos = data.get("photos", [])

    if message.photo:
        # message.photo is a list of PhotoSize objects for the SAME photo (different sizes)
        # Take only the largest (last one) for each photo
        photos.append(message.photo[-1].file_id)
        if len(photos) >= 4:
            await message.answer(
                "⚠️ Максимум 4 фотографии. Дальнейшие фото игнорируются.",
                reply_markup=create_back_keyboard().as_markup()
            )
    elif message.text and message.text.strip().lower() in ["", "none", "нет", "пропустить"]:
        pass

    data["photos"] = photos
    await state.update_data(photos=photos)
    await state.set_state(AdminStates.confirming_giveaway)

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Подтвердить и запланировать", callback_data="confirm_giveaway")
    builder.button(text="⚡ Опубликовать сейчас", callback_data="publish_now")
    builder.button(text="❌ Отмена", callback_data="cancel_giveaway")

    preview_text = f"📝 <b>Предпросмотр розыгрыша:</b>\n\n"
    preview_text += f"🏷 Название: {data['title']}\n"
    preview_text += f"📄 Описание: {data.get('description', 'Нет')}\n"
    preview_text += f"🏆 Победителей: {data['number_of_winners']}\n"

    # Group prizes by name and show total quantity
    prize_groups = {}
    for p in data['prizes']:
        name = p['prize']
        if name not in prize_groups:
            prize_groups[name] = 0
        prize_groups[name] += 1
    
    prize_lines = [f"{name} ({qty}шт.)" for name, qty in prize_groups.items()]
    preview_text += f"🎁 Призы: {', '.join(prize_lines)}\n"
    
    preview_text += f"📅 Начало: {data['start_date'].strftime('%d.%m.%Y %H:%M')}\n"
    preview_text += f"📅 Окончание: {data['end_date'].strftime('%d.%m.%Y %H:%M')}\n"
    preview_text += f"📢 Каналы публикации: {', '.join([str(c) for c in data['channels_to_post']])}\n"
    preview_text += f"🔍 Проверка подписок: {', '.join([str(c) for c in data['channels_to_check']]) if data['channels_to_check'] else 'Нет'}\n"
    preview_text += f"📸 Фото: {len(photos)} шт."

    await message.answer(preview_text, reply_markup=builder.as_markup())


@admin_router.callback_query(F.data == "confirm_giveaway")
async def cb_confirm_giveaway(callback: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    session = get_session()

    giveaway = db.create_giveaway(
        session=session,
        title=data["title"],
        description=data.get("description", ""),
        number_of_winners=data["number_of_winners"],
        prizes=data["prizes"],
        winner_prizes=data["winner_prizes"],
        start_date=data["start_date"],
        end_date=data["end_date"],
        channels_to_post=data["channels_to_post"],
        channels_to_check=data["channels_to_check"],
        photos=data.get("photos", []),
        created_by=callback.from_user.id
    )

    session.commit()
    await state.clear()
    builder = create_main_keyboard()
    await callback.message.edit_text(
        f"✅ Розыгрыш <b>{giveaway.title}</b> создан!\n\n"
        f"ID: {giveaway.id}\n"
        f"Статус: ⏳ Запланирован\n"
        f"Начало: {data['start_date'].strftime('%d.%m.%Y %H:%M')}\n\n"
        f"Бот автоматически опубликует его в указанное время.",
        reply_markup=builder.as_markup()
    )
    await callback.answer()
    session.close()


@admin_router.callback_query(F.data == "publish_now")
async def cb_publish_now(callback: CallbackQuery, state: FSMContext, bot: Bot):
    from bot.scheduler import publish_giveaway as scheduler_publish
    
    data = await state.get_data()
    session = get_session()

    giveaway = db.create_giveaway(
        session=session,
        title=data["title"],
        description=data.get("description", ""),
        number_of_winners=data["number_of_winners"],
        prizes=data["prizes"],
        winner_prizes=data["winner_prizes"],
        start_date=data["start_date"],
        end_date=data["end_date"],
        channels_to_post=data["channels_to_post"],
        channels_to_check=data["channels_to_check"],
        photos=data.get("photos", []),
        created_by=callback.from_user.id
    )

    session.commit()
    await state.clear()
    
    # Publish immediately
    try:
        await scheduler_publish(giveaway.id, bot)
        session.close()
        builder = create_main_keyboard()
        await callback.message.edit_text(
            f"✅ Розыгрыш <b>{giveaway.title}</b> создан и опубликован!\n\n"
            f"ID: {giveaway.id}\n"
            f"Статус: 🟢 Активен\n"
            f"Окончание: {data['end_date'].strftime('%d.%m.%Y %H:%M')}\n\n"
            f"Бот автоматически проведёт розыгрыш в указанное время.",
            reply_markup=builder.as_markup()
        )
    except Exception as e:
        session.close()
        builder = create_main_keyboard()
        await callback.message.edit_text(
            f"❌ Ошибка публикации: {e}\n\n"
            f"Розыгрыш создан, но не опубликован.",
            reply_markup=builder.as_markup()
        )
    await callback.answer()


@admin_router.callback_query(F.data == "cancel_giveaway")
async def cb_cancel_giveaway(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    builder = create_main_keyboard()
    await callback.message.edit_text(
        "❌ Создание розыгрыша отменено.",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


def _format_giveaway_message(data: dict, user) -> str:
    # Limit description length to avoid Telegram caption limit (1024 chars)
    desc = data.get("description", "")
    if desc and len(desc) > 200:
        desc = desc[:197] + "..."
    
    text = f"🎉 <b>РОЗЫГРЫШ!</b>\n\n"
    text += f"🏷 {data['title']}\n\n"
    if desc:
        text += f"{desc}\n\n"
    text += f"🏆 Победителей: {data['number_of_winners']}\n"
    text += "🎁 Призы:\n"
    
    # Group prizes by name
    prize_groups = {}
    for p in data["prizes"]:
        name = p["prize"]
        if name not in prize_groups:
            prize_groups[name] = 0
        prize_groups[name] += 1
    
    for name, qty in prize_groups.items():
        if qty > 1:
            text += f"• {name} ({qty}шт.)\n"
        else:
            text += f"• {name}\n"
    text += f"\n📅 {data['start_date'].strftime('%d.%m %H:%M')} - {data['end_date'].strftime('%d.%m %H:%M')}\n\n"
    text += "👇 Нажмите кнопку для участия!"
    return text


@admin_router.callback_query(F.data == "manage_channels")
async def cb_manage_channels(callback: CallbackQuery):
    session = get_session()
    channels = session.query(Channel).all()

    text = "📢 <b>Управление каналами:</b>\n\n"

    if not channels:
        text += "Каналов пока нет"
    else:
        text += f"Каналов: {len(channels)}\n\n"
        for ch in channels[:50]:
            platform_icon = "📱" if ch.platform == "max" else "✈️"
            text += f"• {platform_icon} {ch.title}"
            if ch.username:
                text += f" (@{ch.username})"
            text += f" [ID: {ch.channel_id}]\n"

        if len(channels) > 50:
            text += f"\n...и ещё {len(channels) - 50}"

    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Добавить канал", callback_data="add_channel")
    for ch in channels[:20]:
        builder.button(
            text=f"🗑️ Удалить «{ch.title}»",
            callback_data=f"delete_channel_{ch.channel_id}"
        )
    builder.button(text="⬅️ Назад", callback_data="back_to_menu")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await callback.answer()
    session.close()


@admin_router.callback_query(F.data == "add_channel")
async def cb_add_channel_request(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "➕ <b>Добавление канала</b>\n\n"
        "Введите ID или username канала:\n\n"
        "Формат ID: -1001234567890\n"
        "Формат username: @channelname\n\n"
        "Бот проверит, является ли он участником и имеет ли права администратора.",
        reply_markup=create_back_keyboard().as_markup()
    )
    await state.set_state(AdminStates.add_channel_request)
    await callback.answer()


@admin_router.message(AdminStates.add_channel_request)
async def proc_add_channel(message: Message, state: FSMContext, bot: Bot):
    raw = message.text.strip()
    session = get_session()

    # Parse channel input
    chat_id = None
    username = None

    if raw.startswith("@"):
        username = raw
    elif raw.startswith("-"):
        try:
            chat_id = int(raw)
        except ValueError:
            await message.answer(
                "❌ Неверный формат ID. Используйте: -1001234567890",
                reply_markup=create_back_keyboard().as_markup()
            )
            session.close()
            return
    else:
        await message.answer(
            "❌ Неверный формат. Введите ID (с -) или username (с @).\n\n"
            "Пример: -1001234567890 или @channelname",
            reply_markup=create_back_keyboard().as_markup()
        )
        session.close()
        return

    # Get chat info
    try:
        if chat_id:
            chat = await bot.get_chat(chat_id)
        elif username:
            chat = await bot.get_chat(username)
        else:
            chat = None
    except Exception as e:
        await message.answer(
            f"❌ Не удалось найти канал: {e}",
            reply_markup=create_back_keyboard().as_markup()
        )
        session.close()
        return

    # Check if bot is member
    try:
        member = await bot.get_chat_member(chat.id, bot.id)
        is_member = member.status in ["member", "administrator", "creator"]
    except Exception:
        is_member = False

    # Check if bot is admin
    is_admin = member.status in ["administrator", "creator"] if is_member else False

    # Check if channel already exists
    existing = session.query(Channel).filter(
        Channel.channel_id == chat.id
    ).first()

    if existing:
        await message.answer(
            f"⚠️ Канал <b>{chat.title}</b> уже добавлен в базу.",
            reply_markup=create_back_keyboard().as_markup()
        )
        session.close()
        return

    # If not member and it's a channel (not group)
    if not is_member and chat.type == "channel":
        # Can't join channel automatically, need invitation
        if chat.username:
            link = f"https://t.me/{chat.username}"
        else:
            link = "Недоступна"

        await message.answer(
            f"⚠️ Бот не является участником канала <b>{chat.title}</b>.\n\n"
            f"Для каналов бот может быть добавлен только по приглашению администратора.\n\n"
            f"Ссылка: {link}\n\n"
            f"Пригласите бота в канал как администратора и попробуйте добавить снова.",
            reply_markup=create_back_keyboard().as_markup()
        )
        session.close()
        return

    # If it's a group and bot is not member, try to join
    if not is_member and chat.type in ["group", "supergroup"]:
        try:
            await bot.join_chat(chat.id)
            is_member = True
        except Exception as e:
            await message.answer(
                f"❌ Не удалось присоединиться к группе: {e}",
                reply_markup=create_back_keyboard().as_markup()
            )
            session.close()
            return

    # Save channel
    channel = Channel(
        title=chat.title,
        username=chat.username,
        channel_id=chat.id,
        platform="telegram"
    )
    session.add(channel)
    session.commit()

    status_text = "✅"
    if is_admin:
        status_text = "✅"
    elif is_member:
        status_text = "⚠️"
    else:
        status_text = "❌"

    await message.answer(
        f"{status_text} Канал <b>{chat.title}</b> добавлен!\n\n"
        f"ID: {chat.id}\n"
        f"Бот является участником: {'✅ Да' if is_member else '❌ Нет'}\n"
        f"Права администратора: {'✅ Да' if is_admin else '❌ Нет'}",
        reply_markup=create_back_keyboard().as_markup()
    )
    session.close()


@admin_router.callback_query(F.data.startswith("delete_channel_"))
async def cb_delete_channel(callback: CallbackQuery):
    channel_id = int(callback.data.split("_")[2])
    session = get_session()

    channel = session.query(Channel).filter(Channel.channel_id == channel_id).first()
    if not channel:
        await callback.answer("Канал не найден", show_alert=True)
        session.close()
        return

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да, удалить", callback_data=f"confirm_delete_channel_{channel_id}")
    builder.button(text="❌ Отмена", callback_data="manage_channels")
    builder.adjust(1)

    await callback.message.edit_text(
        f"⚠️ Удалить канал <b>{channel.title}</b>?\n\n"
        "Это действие нельзя отменить.",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@admin_router.callback_query(F.data.startswith("confirm_delete_channel_"))
async def cb_confirm_delete_channel(callback: CallbackQuery):
    channel_id = int(callback.data.split("_")[3])
    session = get_session()

    channel = session.query(Channel).filter(Channel.channel_id == channel_id).first()
    if not channel:
        await callback.answer("Канал не найден", show_alert=True)
        session.close()
        return

    session.delete(channel)
    session.commit()
    session.close()

    await callback.answer("✅ Канал удалён", show_alert=True)
    await cb_manage_channels(callback)
