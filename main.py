"""
Точка входа приложения.
Запускает одновременно: все Telegram-боты, веб-панель и планировщик напоминаний.
"""

import asyncio
import logging
import signal
import sys
import uvicorn

from app.database import init_db
from app.bot.runner import BotManager
from app.scheduler.reminders import start_scheduler
from app.web.main import create_web_app
from app.config import settings

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[logging.StreamHandler(sys.stdout)],
)
# Снижаем шум от httpx (используется PTB)
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


async def main():
    logger.info("=== Запуск Clinic Bot SaaS ===")

    # 1. Инициализация базы данных (создание таблиц если не существуют)
    logger.info("Инициализация базы данных...")
    await init_db()

    # 2. Загружаем клиники и строим боты
    logger.info("Загрузка клиник из БД...")
    bot_manager = BotManager()
    await bot_manager.load_clinics()

    # 3. Запускаем планировщик напоминаний
    logger.info("Запуск планировщика напоминаний...")
    scheduler = start_scheduler(bot_manager.get_apps())

    # 4. Создаём веб-приложение
    web_app = create_web_app()
    uvicorn_config = uvicorn.Config(
        web_app,
        host="0.0.0.0",
        port=settings.PORT,
        log_level="warning",
    )
    web_server = uvicorn.Server(uvicorn_config)

    # 5. Запускаем всё одновременно
    logger.info("Запуск веб-панели на порту %d...", settings.PORT)
    logger.info("Запуск Telegram-ботов...")

    loop = asyncio.get_running_loop()

    def handle_shutdown(sig):
        logger.info("Получен сигнал %s, завершение работы...", sig.name)
        scheduler.shutdown(wait=False)
        for task in asyncio.all_tasks(loop):
            task.cancel()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, handle_shutdown, sig)

    try:
        await asyncio.gather(
            bot_manager.run_all(),
            web_server.serve(),
        )
    except asyncio.CancelledError:
        logger.info("Приложение завершено.")


if __name__ == "__main__":
    asyncio.run(main())
