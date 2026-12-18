from datetime import datetime, timezone
from aiogram.utils.i18n import gettext, lazy_gettext, I18n
from pathlib import Path

# Russian locale
RU_PATH = Path(__file__).parent / "locales" / "ru"

i18n = I18n(path=RU_PATH, default_locale="ru")


@lazy_gettext()
def _():
    return gettext("default")
