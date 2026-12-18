import os
from pathlib import Path
from dotenv import load_dotenv
from dataclasses import dataclass, field

# Bot version
BOT_VERSION = "1.2"

# Get the directory where this script is located
_APP_DIR = Path(__file__).parent.parent

# Load .env file from project root
_env_path = _APP_DIR / ".env"
if _env_path.exists():
    load_dotenv(_env_path)


@dataclass
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    admin_id: int = int(os.getenv("ADMIN_ID", "0"))
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{_APP_DIR / 'giveaway_bot.db'}")


settings = Settings()
