"""Функции для отправки уведомлений администратору клиники."""

import logging
from telegram import Bot
from telegram.error import TelegramError

logger = logging.getLogger(__name__)


async def notify_admin_new_appointment(bot: Bot, clinic, appointment, doctor) -> None:
    """Уведомляет администратора клиники о новой записи."""
    if not clinic.admin_telegram_id:
        return
    dt = appointment.appointment_datetime
    text = (
        f"📅 <b>Новая запись!</b>\n\n"
        f"👤 Пациент: {appointment.patient_name}\n"
        f"📞 Телефон: {appointment.patient_phone}\n"
        f"👨‍⚕️ Врач: {doctor.name} ({doctor.specialization or '—'})\n"
        f"🕐 Дата и время: {dt.strftime('%d.%m.%Y %H:%M')}\n"
        f"🆔 ID записи: #{appointment.id}"
    )
    await _safe_send(bot, clinic.admin_telegram_id, text)


async def notify_admin_cancellation(bot: Bot, clinic, appointment, doctor) -> None:
    """Уведомляет администратора об отмене записи пациентом."""
    if not clinic.admin_telegram_id:
        return
    dt = appointment.appointment_datetime
    text = (
        f"❌ <b>Запись отменена пациентом</b>\n\n"
        f"👤 Пациент: {appointment.patient_name}\n"
        f"📞 Телефон: {appointment.patient_phone}\n"
        f"👨‍⚕️ Врач: {doctor.name}\n"
        f"🕐 Было запланировано: {dt.strftime('%d.%m.%Y %H:%M')}\n"
        f"🆔 ID записи: #{appointment.id}"
    )
    await _safe_send(bot, clinic.admin_telegram_id, text)


async def send_reminder_24h(bot: Bot, appointment, doctor, clinic) -> None:
    """Напоминание за 24 часа до приёма."""
    if not appointment.patient_telegram_id:
        return
    dt = appointment.appointment_datetime
    text = (
        f"⏰ <b>Напоминание о приёме</b>\n\n"
        f"Завтра в <b>{dt.strftime('%H:%M')}</b> у вас запись "
        f"к врачу <b>{doctor.name}</b>.\n\n"
        f"📍 Адрес: {clinic.address or '—'}\n"
        f"📞 Телефон: {clinic.phone or '—'}\n\n"
        f"Если вы не сможете прийти — напишите нам, "
        f"чтобы освободить время для другого пациента."
    )
    await _safe_send(bot, appointment.patient_telegram_id, text)


async def send_reminder_2h(bot: Bot, appointment, doctor, clinic) -> None:
    """Короткое напоминание за 2 часа до приёма."""
    if not appointment.patient_telegram_id:
        return
    dt = appointment.appointment_datetime
    text = (
        f"🔔 Напоминаем: через 2 часа, в <b>{dt.strftime('%H:%M')}</b>, "
        f"вас ждёт <b>{doctor.name}</b>.\n"
        f"📍 {clinic.address or clinic.name}"
    )
    await _safe_send(bot, appointment.patient_telegram_id, text)


async def _safe_send(bot: Bot, chat_id: int, text: str) -> None:
    """Обёртка с обработкой ошибок, чтобы бот не падал при проблемах с Telegram."""
    try:
        await bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML")
    except TelegramError as e:
        logger.error("Не удалось отправить сообщение в чат %s: %s", chat_id, e)
