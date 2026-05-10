"""Фоновый процесс отправки напоминаний о записях."""

import logging
from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload

from app.database import AsyncSessionLocal
from app.models import Appointment, Doctor, Clinic
from app.bot.notifications import send_reminder_24h, send_reminder_2h

logger = logging.getLogger(__name__)


async def send_reminders(bot_apps: dict) -> None:
    """
    Проверяет записи и отправляет напоминания.
    Вызывается каждые 30 минут планировщиком.
    bot_apps: dict[clinic_id -> Application]
    """
    now = datetime.now()

    # Окно 24-часового напоминания: от 23ч50м до 24ч10м до приёма
    window_24h_start = now + timedelta(hours=23, minutes=50)
    window_24h_end = now + timedelta(hours=24, minutes=10)

    # Окно 2-часового напоминания: от 1ч50м до 2ч10м до приёма
    window_2h_start = now + timedelta(hours=1, minutes=50)
    window_2h_end = now + timedelta(hours=2, minutes=10)

    async with AsyncSessionLocal() as session:
        # Запросы для 24-часового напоминания
        result_24h = await session.execute(
            select(Appointment)
            .options(selectinload(Appointment.doctor), selectinload(Appointment.clinic))
            .where(
                and_(
                    Appointment.appointment_datetime >= window_24h_start,
                    Appointment.appointment_datetime <= window_24h_end,
                    Appointment.status.in_(["scheduled", "confirmed"]),
                    Appointment.reminder_24h_sent.is_(False),
                    Appointment.patient_telegram_id.isnot(None),
                )
            )
        )
        appointments_24h = result_24h.scalars().all()

        # Запросы для 2-часового напоминания
        result_2h = await session.execute(
            select(Appointment)
            .options(selectinload(Appointment.doctor), selectinload(Appointment.clinic))
            .where(
                and_(
                    Appointment.appointment_datetime >= window_2h_start,
                    Appointment.appointment_datetime <= window_2h_end,
                    Appointment.status.in_(["scheduled", "confirmed"]),
                    Appointment.reminder_2h_sent.is_(False),
                    Appointment.patient_telegram_id.isnot(None),
                )
            )
        )
        appointments_2h = result_2h.scalars().all()

        # Отправляем 24-часовые напоминания
        for appt in appointments_24h:
            bot_app = bot_apps.get(appt.clinic_id)
            if not bot_app:
                continue
            try:
                await send_reminder_24h(bot_app.bot, appt, appt.doctor, appt.clinic)
                appt.reminder_24h_sent = True
                logger.info("Напоминание 24ч отправлено: запись #%d", appt.id)
            except Exception as e:
                logger.error("Ошибка отправки напоминания 24ч для записи #%d: %s", appt.id, e)

        # Отправляем 2-часовые напоминания
        for appt in appointments_2h:
            bot_app = bot_apps.get(appt.clinic_id)
            if not bot_app:
                continue
            try:
                await send_reminder_2h(bot_app.bot, appt, appt.doctor, appt.clinic)
                appt.reminder_2h_sent = True
                logger.info("Напоминание 2ч отправлено: запись #%d", appt.id)
            except Exception as e:
                logger.error("Ошибка отправки напоминания 2ч для записи #%d: %s", appt.id, e)

        await session.commit()

    total = len(appointments_24h) + len(appointments_2h)
    if total:
        logger.info("Отправлено напоминаний: %d (24ч: %d, 2ч: %d)", total, len(appointments_24h), len(appointments_2h))


def start_scheduler(bot_apps: dict) -> AsyncIOScheduler:
    """Создаёт и запускает планировщик напоминаний."""
    scheduler = AsyncIOScheduler(timezone="Europe/Moscow")

    scheduler.add_job(
        send_reminders,
        trigger="interval",
        minutes=30,
        kwargs={"bot_apps": bot_apps},
        id="send_reminders",
        replace_existing=True,
        # Запускаем сразу при старте и каждые 30 минут
        next_run_time=datetime.now(),
    )

    scheduler.start()
    logger.info("Планировщик напоминаний запущен (интервал: 30 минут)")
    return scheduler
