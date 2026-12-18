"""
Точка входа для запуска бота.
Работает из любой папки:
  python bot/main.py
  python -m bot
"""
import sys
from pathlib import Path

# Add parent directory to path so 'from bot.*' works
_project_root = Path(__file__).parent.parent.resolve()
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

# Set working directory to bot directory for file operations
import os
os.chdir(_project_root / "bot")

import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from bot.config.settings import settings
from bot.handlers import main_router
from bot.scheduler import start_scheduler
from bot.storage import storage

logging.basicConfig(level=logging.INFO)

bot = Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=storage)

dp.include_routers(main_router)


def get_bot() -> Bot:
    return bot


def get_dp() -> Dispatcher:
    return dp


async def main():
    start_scheduler(bot)
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot stopped")
