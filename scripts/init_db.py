"""
Скрипт для инициализации базы данных и создания начальных данных.
Запуск: python scripts/init_db.py (из папки bot)
"""
import sys
from pathlib import Path

# Add parent directory (bot/) to path so 'from bot.*' works
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from bot.database.models import get_engine, get_session_factory, init_db, User, Admin
from bot.database import db
from bot.config.settings import settings


def init_database():
    """Initialize database and create admin user."""
    engine = get_engine()
    session_factory = get_session_factory(engine)
    init_db(engine)

    session = session_factory()

    try:
        # Check if main admin exists
        main_admin = session.query(User).filter(
            User.telegram_id == settings.admin_id
        ).first()

        if not main_admin:
            main_admin = User(
                telegram_id=settings.admin_id,
                is_admin=True
            )
            session.add(main_admin)
            session.commit()
            print(f"✅ Создан главный администратор ID: {settings.admin_id}")
        else:
            main_admin.is_admin = True
            session.commit()
            print(f"✅ Главный администратор ID: {settings.admin_id} уже существует")

        # Check if admin record exists
        admin_record = session.query(Admin).filter(
            Admin.telegram_id == settings.admin_id
        ).first()

        if not admin_record:
            admin_record = Admin(
                telegram_id=settings.admin_id,
                first_name="Главный"
            )
            session.add(admin_record)
            session.commit()
            print(f"✅ Запись администратора создана")

        print("\n📊 База данных успешно инициализирована!")
        print(f"   Путь: {settings.database_url}")

    finally:
        session.close()


if __name__ == "__main__":
    if not settings.bot_token:
        print("❌ Ошибка: Не указан BOT_TOKEN в .env файле")
        sys.exit(1)

    if settings.admin_id == 0:
        print("❌ Ошибка: Не указан ADMIN_ID в .env файле")
        sys.exit(1)

    init_database()
