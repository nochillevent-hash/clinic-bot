"""Сценарий записи на приём — ConversationHandler."""

import logging
from datetime import date, datetime, timedelta
from typing import Optional, List
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes, ConversationHandler,
    CommandHandler, MessageHandler, CallbackQueryHandler, filters,
)
from sqlalchemy import select, and_

from app.database import AsyncSessionLocal
from app.models import Doctor, Appointment, Patient
from app.bot import states
from app.bot.keyboards import (
    doctors_keyboard, dates_keyboard, times_keyboard,
    confirm_keyboard, main_menu_keyboard, WEEKDAY_TO_KEY,
)
from app.bot.notifications import notify_admin_new_appointment

logger = logging.getLogger(__name__)


# ─── Вспомогательные функции ────────────────────────────────────────────────

async def _get_doctors(clinic_id: int) -> List[Doctor]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Doctor).where(Doctor.clinic_id == clinic_id)
        )
        return result.scalars().all()


async def _get_doctor(doctor_id: int) -> Optional[Doctor]:
    async with AsyncSessionLocal() as session:
        return await session.get(Doctor, doctor_id)


async def _get_free_slots(doctor: Doctor, chosen_date: date) -> List[str]:
    """Возвращает свободные временные слоты для врача на выбранную дату."""
    wh = doctor.working_hours or {}
    start_str = wh.get("start", "09:00")
    end_str = wh.get("end", "17:00")

    start_h, start_m = map(int, start_str.split(":"))
    end_h, end_m = map(int, end_str.split(":"))
    duration = doctor.slot_duration_minutes or 30

    # Генерируем все слоты дня
    all_slots = []
    current = datetime(chosen_date.year, chosen_date.month, chosen_date.day, start_h, start_m)
    end_dt = datetime(chosen_date.year, chosen_date.month, chosen_date.day, end_h, end_m)
    while current < end_dt:
        all_slots.append(current.strftime("%H:%M"))
        current += timedelta(minutes=duration)

    # Исключаем уже занятые слоты
    async with AsyncSessionLocal() as session:
        day_start = datetime(chosen_date.year, chosen_date.month, chosen_date.day, 0, 0)
        day_end = day_start + timedelta(days=1)
        result = await session.execute(
            select(Appointment).where(
                and_(
                    Appointment.doctor_id == doctor.id,
                    Appointment.appointment_datetime >= day_start,
                    Appointment.appointment_datetime < day_end,
                    Appointment.status.in_(["scheduled", "confirmed"]),
                )
            )
        )
        booked = {a.appointment_datetime.strftime("%H:%M") for a in result.scalars().all()}

    # Исключаем прошедшие слоты для сегодняшней даты
    now = datetime.now()
    free = [
        s for s in all_slots
        if s not in booked and (
            chosen_date > date.today() or
            datetime.strptime(s, "%H:%M").replace(
                year=chosen_date.year, month=chosen_date.month, day=chosen_date.day
            ) > now
        )
    ]
    return free


async def _upsert_patient(clinic_id: int, telegram_id: int, name: str, phone: str) -> None:
    """Создаёт или обновляет запись пациента."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Patient).where(
                Patient.clinic_id == clinic_id,
                Patient.telegram_id == telegram_id,
            )
        )
        patient = result.scalar_one_or_none()
        if patient:
            patient.name = name
            patient.phone = phone
        else:
            patient = Patient(
                clinic_id=clinic_id,
                telegram_id=telegram_id,
                name=name,
                phone=phone,
            )
            session.add(patient)
        await session.commit()


# ─── Шаг 1: Начало — показываем список врачей ───────────────────────────────

async def start_appointment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    clinic = context.bot_data["clinic"]
    doctors = await _get_doctors(clinic.id)

    if not doctors:
        await update.message.reply_text(
            "😔 К сожалению, в клинике пока нет доступных врачей.\n"
            "Позвоните нам: " + (clinic.phone or "номер не указан"),
        )
        return ConversationHandler.END

    context.user_data.clear()
    await update.message.reply_text(
        "👨‍⚕️ <b>Выберите врача:</b>",
        parse_mode="HTML",
        reply_markup=doctors_keyboard(doctors),
    )
    return states.CHOOSING_DOCTOR


# ─── Шаг 2: Выбор врача ─────────────────────────────────────────────────────

async def choose_doctor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "cancel_flow":
        await query.edit_message_text("Запись отменена. Если передумаете — нажмите «Записаться».")
        return ConversationHandler.END

    doctor_id = int(query.data.split("_")[1])
    doctor = await _get_doctor(doctor_id)
    if not doctor:
        await query.edit_message_text("Врач не найден. Попробуйте снова.")
        return ConversationHandler.END

    context.user_data["doctor_id"] = doctor_id
    context.user_data["doctor_name"] = f"{doctor.name} ({doctor.specialization or 'врач'})"

    keyboard = dates_keyboard(doctor)
    if not keyboard.inline_keyboard[:-1]:  # только кнопка «Назад» — нет дней
        await query.edit_message_text(
            "😔 У этого врача нет доступных дней для записи в ближайшие 2 недели."
        )
        return ConversationHandler.END

    await query.edit_message_text(
        f"📅 <b>Выберите дату</b> приёма у врача <b>{doctor.name}</b>:",
        parse_mode="HTML",
        reply_markup=keyboard,
    )
    return states.CHOOSING_DATE


# ─── Шаг 3: Выбор даты ──────────────────────────────────────────────────────

async def choose_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "back_to_doctors":
        clinic = context.bot_data["clinic"]
        doctors = await _get_doctors(clinic.id)
        await query.edit_message_text(
            "👨‍⚕️ <b>Выберите врача:</b>",
            parse_mode="HTML",
            reply_markup=doctors_keyboard(doctors),
        )
        return states.CHOOSING_DOCTOR

    chosen_date = date.fromisoformat(query.data.split("_", 1)[1])
    context.user_data["date"] = chosen_date.isoformat()

    doctor_id = context.user_data["doctor_id"]
    doctor = await _get_doctor(doctor_id)
    slots = await _get_free_slots(doctor, chosen_date)

    if not slots:
        await query.edit_message_text(
            "😔 На эту дату все слоты уже заняты. Выберите другой день:",
            reply_markup=dates_keyboard(doctor),
        )
        return states.CHOOSING_DATE

    await query.edit_message_text(
        f"🕐 <b>Выберите время</b> на "
        f"{chosen_date.strftime('%d.%m.%Y')}:",
        parse_mode="HTML",
        reply_markup=times_keyboard(slots),
    )
    return states.CHOOSING_TIME


# ─── Шаг 4: Выбор времени ───────────────────────────────────────────────────

async def choose_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "back_to_dates":
        doctor = await _get_doctor(context.user_data["doctor_id"])
        await query.edit_message_text(
            f"📅 <b>Выберите дату</b>:",
            parse_mode="HTML",
            reply_markup=dates_keyboard(doctor),
        )
        return states.CHOOSING_DATE

    chosen_time = query.data.split("_", 1)[1]
    context.user_data["time"] = chosen_time
    await query.edit_message_text(
        "👤 Введите ваше <b>полное имя</b> (Фамилия Имя Отчество):",
        parse_mode="HTML",
    )
    return states.ENTERING_NAME


# ─── Шаг 5: Ввод имени ──────────────────────────────────────────────────────

async def enter_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    name = update.message.text.strip()
    if len(name) < 2:
        await update.message.reply_text("Пожалуйста, введите корректное имя.")
        return states.ENTERING_NAME

    context.user_data["patient_name"] = name
    await update.message.reply_text(
        "📞 Введите ваш <b>номер телефона</b>:",
        parse_mode="HTML",
    )
    return states.ENTERING_PHONE


# ─── Шаг 6: Ввод телефона ───────────────────────────────────────────────────

async def enter_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    phone = update.message.text.strip()
    # Минимальная валидация: должны быть цифры
    digits = "".join(filter(str.isdigit, phone))
    if len(digits) < 10:
        await update.message.reply_text(
            "Пожалуйста, введите корректный номер телефона (не менее 10 цифр)."
        )
        return states.ENTERING_PHONE

    context.user_data["patient_phone"] = phone

    # Показываем итог для подтверждения
    d = context.user_data
    clinic = context.bot_data["clinic"]
    chosen_dt = datetime.strptime(f"{d['date']} {d['time']}", "%Y-%m-%d %H:%M")

    summary = (
        f"📋 <b>Подтвердите запись:</b>\n\n"
        f"🏥 Клиника: {clinic.name}\n"
        f"👨‍⚕️ Врач: {d['doctor_name']}\n"
        f"📅 Дата: {chosen_dt.strftime('%d.%m.%Y')}\n"
        f"🕐 Время: {chosen_dt.strftime('%H:%M')}\n"
        f"👤 Пациент: {d['patient_name']}\n"
        f"📞 Телефон: {phone}"
    )
    await update.message.reply_text(
        summary,
        parse_mode="HTML",
        reply_markup=confirm_keyboard(),
    )
    return states.CONFIRMING


# ─── Шаг 7: Подтверждение ───────────────────────────────────────────────────

async def confirm_appointment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "confirm_no":
        await query.edit_message_text(
            "Запись отменена. Нажмите «Записаться» чтобы начать заново.",
        )
        return ConversationHandler.END

    # Сохраняем запись в БД
    d = context.user_data
    clinic = context.bot_data["clinic"]
    chosen_dt = datetime.strptime(f"{d['date']} {d['time']}", "%Y-%m-%d %H:%M")

    async with AsyncSessionLocal() as session:
        # Проверяем что слот всё ещё свободен (защита от гонки)
        existing = await session.execute(
            select(Appointment).where(
                Appointment.doctor_id == d["doctor_id"],
                Appointment.appointment_datetime == chosen_dt,
                Appointment.status.in_(["scheduled", "confirmed"]),
            )
        )
        if existing.scalar_one_or_none():
            await query.edit_message_text(
                "😔 К сожалению, этот слот только что заняли. "
                "Пожалуйста, выберите другое время.",
                reply_markup=main_menu_keyboard(),
            )
            return ConversationHandler.END

        appointment = Appointment(
            clinic_id=clinic.id,
            doctor_id=d["doctor_id"],
            patient_name=d["patient_name"],
            patient_phone=d["patient_phone"],
            patient_telegram_id=update.effective_user.id,
            appointment_datetime=chosen_dt,
            status="scheduled",
        )
        session.add(appointment)
        await session.flush()  # получаем id

        # Подгружаем врача для уведомления
        doctor = await session.get(Doctor, d["doctor_id"])
        appointment_id = appointment.id
        await session.commit()

    # Сохраняем / обновляем пациента
    await _upsert_patient(
        clinic.id,
        update.effective_user.id,
        d["patient_name"],
        d["patient_phone"],
    )

    # Подтверждение пациенту
    confirmation = (
        f"✅ <b>Вы записаны!</b>\n\n"
        f"🏥 {clinic.name}\n"
        f"👨‍⚕️ {d['doctor_name']}\n"
        f"📅 {chosen_dt.strftime('%d.%m.%Y')} в {chosen_dt.strftime('%H:%M')}\n"
        f"📍 {clinic.address or '—'}\n\n"
        f"Мы напомним вам за 24 часа и за 2 часа до приёма.\n"
        f"Ваш номер записи: <b>#{appointment_id}</b>"
    )
    await query.edit_message_text(confirmation, parse_mode="HTML")

    # Уведомляем администратора клиники
    async with AsyncSessionLocal() as session:
        appt = await session.get(Appointment, appointment_id)
        dr = await session.get(Doctor, d["doctor_id"])
        await notify_admin_new_appointment(query.get_bot(), clinic, appt, dr)

    context.user_data.clear()
    return ConversationHandler.END


# ─── Обработчик отмены сценария ─────────────────────────────────────────────

async def cancel_conversation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text(
        "Запись отменена. Нажмите «Записаться» чтобы начать заново.",
        reply_markup=main_menu_keyboard(),
    )
    return ConversationHandler.END


# ─── Сборка ConversationHandler ─────────────────────────────────────────────

def build_appointment_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            MessageHandler(
                filters.Regex(r"(?i)^(записаться|запись|хочу записаться|📅 записаться)$"),
                start_appointment,
            ),
        ],
        states={
            states.CHOOSING_DOCTOR: [CallbackQueryHandler(choose_doctor)],
            states.CHOOSING_DATE: [CallbackQueryHandler(choose_date)],
            states.CHOOSING_TIME: [CallbackQueryHandler(choose_time)],
            states.ENTERING_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, enter_name)
            ],
            states.ENTERING_PHONE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, enter_phone)
            ],
            states.CONFIRMING: [CallbackQueryHandler(confirm_appointment)],
        },
        fallbacks=[CommandHandler("cancel", cancel_conversation)],
        name="appointment_conversation",
        persistent=False,
    )
