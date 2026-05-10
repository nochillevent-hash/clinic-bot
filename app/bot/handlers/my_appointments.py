"""Сценарии: «Мои записи» и «Отмена записи»."""

import logging
from datetime import datetime
from telegram import Update
from telegram.ext import ContextTypes, CallbackQueryHandler, MessageHandler, filters
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database import AsyncSessionLocal
from app.models import Appointment, Doctor
from app.bot.keyboards import my_appointments_keyboard, cancel_confirm_keyboard, main_menu_keyboard
from app.bot.notifications import notify_admin_cancellation

logger = logging.getLogger(__name__)


async def my_appointments_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает список предстоящих записей пациента."""
    telegram_id = update.effective_user.id
    clinic_id = context.bot_data["clinic"].id

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Appointment)
            .options(selectinload(Appointment.doctor))
            .where(
                Appointment.clinic_id == clinic_id,
                Appointment.patient_telegram_id == telegram_id,
                Appointment.appointment_datetime >= datetime.now(),
                Appointment.status.in_(["scheduled", "confirmed"]),
            )
            .order_by(Appointment.appointment_datetime)
        )
        appointments = result.scalars().all()

    if not appointments:
        await update.message.reply_text(
            "📋 У вас нет предстоящих записей.\n\n"
            "Нажмите «Записаться» чтобы записаться на приём.",
            reply_markup=main_menu_keyboard(),
        )
        return

    text_lines = [f"📋 <b>Ваши предстоящие записи ({len(appointments)}):</b>\n"]
    for i, appt in enumerate(appointments, 1):
        dt = appt.appointment_datetime
        text_lines.append(
            f"{i}. <b>{dt.strftime('%d.%m.%Y %H:%M')}</b>\n"
            f"   👨‍⚕️ {appt.doctor.name}\n"
            f"   🆔 #{appt.id}"
        )

    await update.message.reply_text(
        "\n".join(text_lines),
        parse_mode="HTML",
        reply_markup=my_appointments_keyboard(appointments),
    )


async def cancel_appointment_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает запрос подтверждения при нажатии «Отменить запись»."""
    query = update.callback_query
    await query.answer()

    appointment_id = int(query.data.split("_")[2])

    async with AsyncSessionLocal() as session:
        appt = await session.get(Appointment, appointment_id)
        if not appt:
            await query.edit_message_text("Запись не найдена.")
            return
        dt = appt.appointment_datetime

    await query.edit_message_text(
        f"❓ <b>Вы уверены, что хотите отменить запись?</b>\n\n"
        f"📅 {dt.strftime('%d.%m.%Y %H:%M')}\n"
        f"🆔 #{appointment_id}",
        parse_mode="HTML",
        reply_markup=cancel_confirm_keyboard(appointment_id),
    )


async def do_cancel_appointment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выполняет отмену записи после подтверждения."""
    query = update.callback_query
    await query.answer()

    if query.data == "back_to_list":
        # Возвращаемся к списку — просто вызываем показ записей заново
        await query.delete_message()
        await my_appointments_handler(update, context)
        return

    appointment_id = int(query.data.split("_")[2])
    clinic = context.bot_data["clinic"]

    async with AsyncSessionLocal() as session:
        appt = await session.get(Appointment, appointment_id)
        if not appt or appt.clinic_id != clinic.id:
            await query.edit_message_text("Запись не найдена.")
            return
        if appt.patient_telegram_id != update.effective_user.id:
            await query.edit_message_text("Это не ваша запись.")
            return

        doctor = await session.get(Doctor, appt.doctor_id)
        appt.status = "cancelled"
        await session.commit()

    await query.edit_message_text(
        f"✅ Запись #{appointment_id} успешно отменена.\n\n"
        f"Если хотите записаться снова — нажмите «Записаться».",
        reply_markup=main_menu_keyboard(),
    )

    # Уведомляем администратора об отмене
    await notify_admin_cancellation(query.get_bot(), clinic, appt, doctor)


def build_my_appointments_handlers() -> list:
    """Возвращает список обработчиков для раздела «Мои записи»."""
    return [
        MessageHandler(
            filters.Regex(r"(?i)^(мои записи|📋 мои записи|мои приёмы)$"),
            my_appointments_handler,
        ),
        CallbackQueryHandler(cancel_appointment_prompt, pattern=r"^cancel_appt_\d+$"),
        CallbackQueryHandler(do_cancel_appointment, pattern=r"^(do_cancel_\d+|back_to_list)$"),
    ]
