"""Менеджер ботов — запускает отдельный бот для каждой клиники."""

import asyncio
import logging
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters,
)
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import Clinic
from app.bot.handlers.start import start_handler, help_handler
from app.bot.handlers.appointment import build_appointment_handler
from app.bot.handlers.my_appointments import build_my_appointments_handlers
from app.bot.handlers.ai_assistant import ai_assistant_handler

logger = logging.getLogger(__name__)


def _build_application(clinic: Clinic) -> Application:
    """Создаёт и настраивает Application для одной клиники."""
    app = (
        Application.builder()
        .token(clinic.telegram_bot_token)
        .build()
    )

    # Сохраняем клинику в bot_data — доступно во всех хэндлерах
    app.bot_data["clinic"] = clinic
    app.bot_data["clinic_id"] = clinic.id

    # Базовые команды
    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("help", help_handler))

    # Сценарий записи (ConversationHandler должен быть до общих фильтров)
    app.add_handler(build_appointment_handler())

    # Сценарии «Мои записи» и отмена
    for handler in build_my_appointments_handlers():
        app.add_handler(handler)

    # Всё остальное — обрабатывает Claude
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, ai_assistant_handler)
    )

    return app


class BotManager:
    """Управляет жизненным циклом всех ботов клиник."""

    def __init__(self):
        self._apps: dict[int, Application] = {}

    async def load_clinics(self) -> None:
        """Загружает все клиники из БД и создаёт для каждой Application."""
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(Clinic))
            clinics = result.scalars().all()

        if not clinics:
            logger.warning("В базе данных нет клиник. Добавьте клинику через scripts/add_clinic.py")
            return

        for clinic in clinics:
            if not clinic.telegram_bot_token:
                logger.warning("Клиника #%d (%s) не имеет токена бота — пропускаем", clinic.id, clinic.name)
                continue
            app = _build_application(clinic)
            self._apps[clinic.id] = app
            logger.info("Бот для клиники «%s» (ID=%d) инициализирован", clinic.name, clinic.id)

    def get_apps(self) -> dict[int, Application]:
        return self._apps

    async def run_all(self) -> None:
        """Запускает все боты одновременно через asyncio."""
        if not self._apps:
            logger.warning("Нет ботов для запуска.")
            # Держим процесс живым чтобы веб-панель продолжала работать
            await asyncio.Event().wait()
            return

        async with asyncio.TaskGroup() as tg:
            for clinic_id, app in self._apps.items():
                tg.create_task(_run_single_bot(app, clinic_id))


async def _run_single_bot(app: Application, clinic_id: int) -> None:
    """Запускает polling для одного бота с обработкой ошибок."""
    logger.info("Запуск бота для клиники ID=%d ...", clinic_id)
    try:
        async with app:
            await app.start()
            await app.updater.start_polling(drop_pending_updates=True)
            logger.info("Бот клиники ID=%d запущен и слушает обновления", clinic_id)
            # Ждём пока не будет получен сигнал остановки
            await asyncio.Event().wait()
    except asyncio.CancelledError:
        logger.info("Бот клиники ID=%d останавливается...", clinic_id)
        raise
    except Exception as e:
        logger.error("Ошибка бота клиники ID=%d: %s", clinic_id, e, exc_info=True)
