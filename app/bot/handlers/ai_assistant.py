"""Обработчик свободных вопросов через HTTP запрос к Claude API."""

import asyncio
import json
import logging
import re
from datetime import datetime

import httpx
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, MessageHandler, filters
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models import FAQ, Appointment, Doctor, Patient

logger = logging.getLogger(__name__)

APPOINTMENT_KEYWORDS = [
    "записат", "запишите", "хочу к врачу", "попасть на приём",
    "попасть на прием", "приём", "прием", "записаться",
]


def _wants_appointment(text: str) -> bool:
    """Возвращает True если сообщение содержит намерение записаться."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in APPOINTMENT_KEYWORDS)


async def _get_faq_text(clinic_id: int) -> str:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(FAQ).where(FAQ.clinic_id == clinic_id)
        )
        faqs = result.scalars().all()
    if not faqs:
        return ""
    return "\n".join([f"Q: {f.question}\nA: {f.answer}" for f in faqs])


def _call_claude_http(system_prompt: str, history: list, api_key: str) -> str:
    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json"
            },
            json={
                "model": "claude-haiku-4-5-20251001",
                "max_tokens": 1024,
                "system": system_prompt,
                "messages": history
            }
        )
        data = response.json()
        logger.info(f"Claude API response: {data}")
        return data["content"][0]["text"]


async def _save_appointment_from_claude(
    clinic_id: int,
    telegram_id: int,
    data: dict,
) -> Appointment | None:
    """
    Ищет врача по имени и сохраняет запись в БД.
    Возвращает объект Appointment или None если врач не найден.
    """
    async with AsyncSessionLocal() as session:
        # Ищем врача по частичному совпадению имени
        result = await session.execute(
            select(Doctor).where(
                Doctor.clinic_id == clinic_id,
                Doctor.name.ilike(f"%{data['doctor']}%"),
            )
        )
        doctor = result.scalar_one_or_none()
        if not doctor:
            logger.warning("Врач '%s' не найден в клинике %d", data["doctor"], clinic_id)
            return None

        appt_dt = datetime.strptime(data["datetime"], "%Y-%m-%d %H:%M")

        appointment = Appointment(
            clinic_id=clinic_id,
            doctor_id=doctor.id,
            patient_name=data["name"],
            patient_phone=data["phone"],
            patient_telegram_id=telegram_id,
            appointment_datetime=appt_dt,
            status="scheduled",
        )
        session.add(appointment)

        # Обновляем или создаём запись пациента
        p_result = await session.execute(
            select(Patient).where(
                Patient.clinic_id == clinic_id,
                Patient.telegram_id == telegram_id,
            )
        )
        patient = p_result.scalar_one_or_none()
        if patient:
            patient.name = data["name"]
            patient.phone = data["phone"]
        else:
            session.add(Patient(
                clinic_id=clinic_id,
                telegram_id=telegram_id,
                name=data["name"],
                phone=data["phone"],
            ))

        await session.commit()
        await session.refresh(appointment)
        return appointment


async def ai_assistant_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        clinic = context.bot_data.get("clinic")
        if not clinic:
            await update.message.reply_text("Бот не настроен.")
            return

        user_message = update.message.text

        # Перехватываем намерение записаться и показываем кнопку
        keywords = [
            "записаться", "запишите", "запись", "приём",
            "прием", "хочу к врачу", "попасть к врачу",
            "хочу записаться", "можно записаться",
        ]
        user_lower = user_message.lower()
        wants_appointment = any(kw in user_lower for kw in keywords)

        if wants_appointment:
            from telegram import ReplyKeyboardMarkup, KeyboardButton
            keyboard = ReplyKeyboardMarkup(
                [[KeyboardButton("📅 Записаться")]],
                resize_keyboard=True,
                one_time_keyboard=True,
            )
            await update.message.reply_text(
                "Для записи нажмите кнопку ниже 👇",
                reply_markup=keyboard,
            )
            return

        # Получаем историю диалога
        history = context.user_data.get("history", [])
        history.append({"role": "user", "content": user_message})
        if len(history) > 10:
            history = history[-10:]

        faq_text = await _get_faq_text(clinic.id)

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Doctor).where(Doctor.clinic_id == clinic.id)
            )
            doctors = result.scalars().all()

        doctors_text = ""
        if doctors:
            doctors_list = []
            for d in doctors:
                doctors_list.append(f"- {d.name} ({d.specialization or 'специализация не указана'})")
            doctors_text = "\n".join(doctors_list)

        system_prompt = f"""Ты — помощник клиники {clinic.name}.

ГЛАВНЫЕ ПРАВИЛА:
- НЕ здоровайся если человек уже написал что-то конкретное
- НЕ задавай больше одного вопроса за раз
- НЕ используй звёздочки ** и решётки ## — пиши обычным текстом
- Используй эмодзи 1-2 штуки максимум
- Пиши коротко и по делу — максимум 3-4 предложения

ЕСЛИ ХОТЯТ ЗАПИСАТЬСЯ:
- Если уже назвали время — уточни только имя и телефон
- Не задавай лишних вопросов
- Подтверди запись чётко

ЕСЛИ СПРАШИВАЮТ О СИМПТОМАХ:
- Одним предложением скажи к какому врачу идти
- Предложи записаться

КОГДА ПАЦИЕНТ НАЗВАЛ: имя, телефон, врача и время —
верни ответ строго в таком формате:

ЗАПИСЬ:{{"name":"имя","phone":"телефон","doctor":"врач","datetime":"YYYY-MM-DD HH:MM"}}
ТЕКСТ:Подтверждение для пациента

После ЗАПИСЬ: идёт JSON одной строкой, после ТЕКСТ: — сообщение пациенту.

ВРАЧИ КЛИНИКИ:
{doctors_text if doctors_text else 'список уточняется'}

При записи используй ТОЧНОЕ имя врача из этого списка.

ИНФОРМАЦИЯ О КЛИНИКЕ:
Название: {clinic.name}
Адрес: {clinic.address or 'уточняется'}
Телефон: {clinic.phone or 'уточняется'}
Часы работы: Пн-Пт 9:00-18:00

{f'FAQ:{chr(10)}{faq_text}' if faq_text else ''}

Язык: русский. Тон: дружелюбный но краткий."""

        response_text = await asyncio.to_thread(
            _call_claude_http, system_prompt, history, settings.ANTHROPIC_API_KEY
        )

        # Парсим ответ: если Claude вернул структуру ЗАПИСЬ/ТЕКСТ — сохраняем в БД
        if response_text.startswith("ЗАПИСЬ:"):
            lines = response_text.split("\n", 1)
            json_line = lines[0].replace("ЗАПИСЬ:", "", 1).strip()
            patient_text = lines[1].replace("ТЕКСТ:", "", 1).strip() if len(lines) > 1 else "Запись оформлена!"

            try:
                appt_data = json.loads(json_line)
                appointment = await _save_appointment_from_claude(
                    clinic_id=clinic.id,
                    telegram_id=update.effective_user.id,
                    data=appt_data,
                )
                if appointment:
                    logger.info("Запись #%d создана через AI-диалог", appointment.id)
                    # Сбрасываем историю после успешной записи
                    context.user_data["history"] = []
                else:
                    patient_text = (
                        f"Не удалось найти врача «{appt_data.get('doctor')}» в нашей клинике. "
                        f"Пожалуйста, уточните имя врача или позвоните нам: {clinic.phone or '—'}"
                    )
            except (json.JSONDecodeError, KeyError, ValueError) as e:
                logger.error("Ошибка парсинга JSON из ответа Claude: %s | raw: %s", e, json_line)
                patient_text = response_text  # показываем сырой ответ если парсинг не удался

            await update.message.reply_text(patient_text)
        else:
            # Обычный ответ — сохраняем в историю и отправляем
            history.append({"role": "assistant", "content": response_text})
            context.user_data["history"] = history
            await update.message.reply_text(response_text)

    except Exception as e:
        logger.error(f"Ошибка: {e}")
        await update.message.reply_text("Произошла ошибка. Пожалуйста, попробуйте позже.")


def get_ai_assistant_handler():
    return MessageHandler(filters.TEXT & ~filters.COMMAND, ai_assistant_handler)
