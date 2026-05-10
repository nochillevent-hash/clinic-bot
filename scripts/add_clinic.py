"""
Скрипт для добавления новой клиники в базу данных.

Использование:
    python scripts/add_clinic.py

Скрипт запросит все необходимые данные в интерактивном режиме.
"""

import asyncio
import sys
import os

# Добавляем корень проекта в путь
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import init_db, AsyncSessionLocal
from app.models import Clinic
from app.web.auth import hash_password


async def add_clinic():
    print("=== Добавление новой клиники ===\n")

    # Собираем данные
    name = input("Название клиники: ").strip()
    if not name:
        print("Ошибка: название не может быть пустым")
        return

    address = input("Адрес (Enter — пропустить): ").strip() or None
    phone = input("Телефон (Enter — пропустить): ").strip() or None
    token = input("Telegram Bot Token (от @BotFather): ").strip()
    if not token:
        print("Ошибка: токен бота обязателен")
        return

    admin_tg = input("Telegram ID администратора (Enter — пропустить): ").strip()
    admin_telegram_id = int(admin_tg) if admin_tg.isdigit() else None

    password = input("Пароль для веб-панели: ").strip()
    if not password:
        print("Ошибка: пароль не может быть пустым")
        return

    # Стандартные часы работы по умолчанию
    working_hours = {
        "mon": "9:00-18:00",
        "tue": "9:00-18:00",
        "wed": "9:00-18:00",
        "thu": "9:00-18:00",
        "fri": "9:00-18:00",
    }

    # Инициализируем БД и создаём запись
    await init_db()

    async with AsyncSessionLocal() as session:
        clinic = Clinic(
            name=name,
            address=address,
            phone=phone,
            telegram_bot_token=token,
            admin_telegram_id=admin_telegram_id,
            admin_password_hash=hash_password(password),
            working_hours=working_hours,
        )
        session.add(clinic)
        await session.commit()
        await session.refresh(clinic)

    print(f"\n✅ Клиника успешно добавлена!")
    print(f"   ID клиники: {clinic.id}")
    print(f"   Название:   {clinic.name}")
    print(f"\nДля входа в веб-панель используйте:")
    print(f"   ID: {clinic.id}")
    print(f"   Пароль: (тот что вы ввели)")
    print(f"\nЧасы работы по умолчанию: Пн-Пт 9:00-18:00")
    print(f"Измените их в разделе «Настройки» веб-панели.")


if __name__ == "__main__":
    asyncio.run(add_clinic())
