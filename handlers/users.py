from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder, InlineKeyboardButton
from datetime import datetime, timezone

from bot.database.models import get_engine, get_session_factory, init_db, User
from bot.database import db
from bot.config.settings import BOT_VERSION

engine = get_engine()
session_factory = get_session_factory(engine)
init_db(engine)

users_router = Router()


def get_session():
    return session_factory()


@users_router.message(Command("start"))
async def cmd_start(message: Message):
    session = get_session()
    db.get_or_create_user(
        session=session,
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        last_name=message.from_user.last_name
    )
    session.close()

    builder = InlineKeyboardBuilder()
    builder.button(text="ℹ️ О боте", callback_data="about")
    builder.button(text="📖 Инструкция", callback_data="help")
    builder.adjust(1)

    await message.answer(
        "🎉 <b>Бот розыгрышей!</b>\n\n"
        "Автоматические розыгрыши призов в Telegram.\n\n"
        "Администраторы: /admin — панель управления",
        reply_markup=builder.as_markup()
    )


@users_router.callback_query(F.data == "about")
async def cb_about(callback: CallbackQuery):
    await callback.answer()
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data="back_to_start")
    builder.adjust(1)

    await callback.message.edit_text(
        "ℹ️ <b>О боте</b>\n\n"
        "Автоматические розыгрыши призов.\n\n"
        "Функции:\n"
        "• Создание розыгрышей\n"
        "• Проверка подписок\n"
        "• Автоматический выбор победителей\n"
        "• Статистика\n\n"
        f"Версия: {BOT_VERSION}",
        reply_markup=builder.as_markup()
    )


@users_router.callback_query(F.data == "help")
async def cb_help(callback: CallbackQuery):
    await callback.answer()
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data="back_to_start")
    builder.adjust(1)

    await callback.message.edit_text(
        "📖 <b>Инструкция</b>\n\n"
        "<b>Участникам:</b>\n"
        "1. Найдите розыгрыш\n"
        "2. Нажмите «Участвовать»\n"
        "3. Бот проверит подписки\n"
        "4. Вы зарегистрированы!\n\n"
        "<b>Администраторам:</b>\n"
        "1. /admin\n"
        "2. Создать розыгрыш\n"
        "3. Заполните поля по шагам\n"
        "4. Подтвердите создание",
        reply_markup=builder.as_markup()
    )


@users_router.callback_query(F.data == "back_to_start")
async def cb_back_to_start(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="ℹ️ О боте", callback_data="about")
    builder.button(text="📖 Инструкция", callback_data="help")
    builder.adjust(1)

    await callback.message.edit_text(
        "🎉 <b>Бот розыгрышей!</b>\n\n"
        "Автоматические розыгрыши призов в Telegram.",
        reply_markup=builder.as_markup()
    )
    await callback.answer()
