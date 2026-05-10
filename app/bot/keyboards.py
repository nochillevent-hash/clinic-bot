"""Фабрики клавиатур для Telegram-бота."""

from datetime import date, timedelta
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup


DAYS_RU = {
    "mon": "Пн", "tue": "Вт", "wed": "Ср",
    "thu": "Чт", "fri": "Пт", "sat": "Сб", "sun": "Вс",
}

WEEKDAY_TO_KEY = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

MONTHS_RU = [
    "", "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    """Главное меню пациента."""
    return ReplyKeyboardMarkup(
        [["📅 Записаться", "📋 Мои записи"]],
        resize_keyboard=True,
        one_time_keyboard=False,
    )


def doctors_keyboard(doctors: list) -> InlineKeyboardMarkup:
    """Список врачей кнопками."""
    buttons = [
        [InlineKeyboardButton(
            f"{d.name} — {d.specialization or 'Врач'}",
            callback_data=f"doc_{d.id}",
        )]
        for d in doctors
    ]
    buttons.append([InlineKeyboardButton("❌ Отмена", callback_data="cancel_flow")])
    return InlineKeyboardMarkup(buttons)


def dates_keyboard(doctor) -> InlineKeyboardMarkup:
    """Ближайшие 7 рабочих дней врача."""
    working_days = doctor.working_days or []
    buttons = []
    today = date.today()

    for i in range(14):  # смотрим до 14 дней вперёд, чтобы найти 7 рабочих
        d = today + timedelta(days=i)
        day_key = WEEKDAY_TO_KEY[d.weekday()]
        if day_key in working_days:
            label = f"{d.day} {MONTHS_RU[d.month]} ({DAYS_RU[day_key]})"
            buttons.append([InlineKeyboardButton(label, callback_data=f"date_{d.isoformat()}")])
        if len(buttons) >= 7:
            break

    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_doctors")])
    return InlineKeyboardMarkup(buttons)


def times_keyboard(slots: list[str]) -> InlineKeyboardMarkup:
    """Свободные временные слоты — по 3 кнопки в ряд."""
    buttons = []
    row = []
    for slot in slots:
        row.append(InlineKeyboardButton(slot, callback_data=f"time_{slot}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_dates")])
    return InlineKeyboardMarkup(buttons)


def confirm_keyboard() -> InlineKeyboardMarkup:
    """Подтверждение записи."""
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Подтвердить", callback_data="confirm_yes"),
            InlineKeyboardButton("❌ Отменить", callback_data="confirm_no"),
        ]
    ])


def my_appointments_keyboard(appointments: list) -> InlineKeyboardMarkup:
    """Список записей пациента с кнопкой отмены."""
    buttons = []
    for appt in appointments:
        dt = appt.appointment_datetime
        label = (
            f"🕐 {dt.strftime('%d.%m.%Y %H:%M')} — {appt.doctor.name}"
        )
        buttons.append([InlineKeyboardButton(label, callback_data=f"view_{appt.id}")])
        buttons.append([InlineKeyboardButton(
            "❌ Отменить эту запись", callback_data=f"cancel_appt_{appt.id}"
        )])
    return InlineKeyboardMarkup(buttons)


def cancel_confirm_keyboard(appointment_id: int) -> InlineKeyboardMarkup:
    """Подтверждение отмены записи."""
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Да, отменить", callback_data=f"do_cancel_{appointment_id}"),
            InlineKeyboardButton("◀️ Назад", callback_data="back_to_list"),
        ]
    ])
