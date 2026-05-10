"""Обработчик команды /start и главного меню."""

import logging
from telegram import Update
from telegram.ext import ContextTypes
from app.bot.keyboards import main_menu_keyboard

logger = logging.getLogger(__name__)


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Приветственное сообщение при запуске бота."""
    clinic = context.bot_data["clinic"]
    name = update.effective_user.first_name or "пациент"
    text = (
        f"👋 Здравствуйте, <b>{name}</b>!\n\n"
        f"Добро пожаловать в бот клиники <b>{clinic.name}</b>.\n\n"
        f"Я помогу вам:\n"
        f"• 📅 Записаться на приём к врачу\n"
        f"• 📋 Посмотреть ваши записи\n"
        f"• ❓ Ответить на вопросы о клинике\n\n"
        f"Выберите действие в меню ниже."
    )
    await update.message.reply_text(
        text,
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(),
    )


async def help_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /help."""
    clinic = context.bot_data["clinic"]
    text = (
        f"📌 <b>Как пользоваться ботом</b>\n\n"
        f"<b>Записаться</b> — нажмите кнопку «Записаться» "
        f"и следуйте инструкциям бота.\n\n"
        f"<b>Мои записи</b> — просмотр и отмена ваших записей.\n\n"
        f"<b>Любой вопрос</b> — просто напишите текстом, "
        f"я постараюсь помочь.\n\n"
        f"📞 Телефон клиники: {clinic.phone or '—'}\n"
        f"📍 Адрес: {clinic.address or '—'}"
    )
    await update.message.reply_text(text, parse_mode="HTML")
