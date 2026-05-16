import asyncio
import logging
import sys
import time

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError
from aiogram.fsm.storage.memory import MemoryStorage

from app.config import Settings, load_settings
from app.handlers import register_handlers
from app.media import intro_hero_photo, list_videos
from app.middlewares.settings_mw import SettingsMiddleware


async def _run_polling_once(settings: Settings) -> None:
    """Один цикл поллинга на одном event loop; сессию закрываем, чтобы повторный asyncio.run не ловил 'different event loop'."""
    bot = Bot(
        settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    try:
        dp = Dispatcher(storage=MemoryStorage())
        dp.update.outer_middleware(SettingsMiddleware(settings))
        register_handlers(dp)
        await dp.start_polling(bot)
    finally:
        try:
            await bot.session.close()
        except Exception:
            pass


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,
    )
    settings = load_settings()
    hero = intro_hero_photo()
    if hero:
        logging.info("Первый экран /start: фото %s", hero.name)
    else:
        logging.warning(
            "Не найден 2026-05-13 20.00.51.jpg — первое сообщение /start без этой картинки "
            "(положи файл в корень bot_pf_client, см. media.py)."
        )
    vids = list_videos()
    if vids:
        logging.info("Найдены видео для бота (%d): %s", len(vids), ", ".join(p.name for p in vids[:8]))
        if len(vids) > 8:
            logging.info("… и ещё %d файл(ов)", len(vids) - 8)
    else:
        logging.info(
            "Ролики .mp4 в каталоге бота не найдены — при необходимости см. media.py и BOT_VIDEO_DIR."
        )
    logging.info("Bot starting (polling)...")
    max_net_attempts = 5
    for net_attempt in range(1, max_net_attempts + 1):
        try:
            asyncio.run(_run_polling_once(settings))
            break
        except TelegramNetworkError as e:
            logging.warning(
                "Нет стабильной связи с Telegram (%s). Пауза 8 с, попытка %s/%s.",
                e,
                net_attempt,
                max_net_attempts,
            )
            if net_attempt == max_net_attempts:
                logging.error(
                    "Проверь интернет, VPN или блокировку api.telegram.org — бот не смог подключиться."
                )
                raise
            time.sleep(8)


if __name__ == "__main__":
    main()
