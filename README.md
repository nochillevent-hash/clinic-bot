# Clinic Bot SaaS

Мультитенантная платформа для автоматизации записи пациентов в частных медицинских клиниках.
Каждая клиника получает собственного Telegram-бота и веб-панель управления.

## Возможности

- 📅 **Запись на приём** — пошаговый диалог с выбором врача, даты, времени
- 📋 **Мои записи** — просмотр и отмена записей прямо в боте
- 🔔 **Напоминания** — автоматически за 24 часа и за 2 часа до приёма
- 🤖 **ИИ-ассистент** — ответы на свободные вопросы через Claude API
- 🏥 **Веб-панель** — управление расписанием, врачами, FAQ и статистикой
- 🏢 **Мультитенантность** — одна кодовая база, неограниченное число клиник

## Стек технологий

| Компонент | Технология |
|---|---|
| Telegram-бот | python-telegram-bot 21 |
| ИИ | Anthropic Claude (claude-haiku) |
| База данных | PostgreSQL + SQLAlchemy 2.0 (async) |
| Веб-панель | FastAPI + Jinja2 + Bootstrap 5 |
| Планировщик | APScheduler |
| Деплой | Railway / Render |

## Быстрый старт

### 1. Клонирование и зависимости

```bash
git clone <url>
cd clinic-bot
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Настройка окружения

```bash
cp .env.example .env
```

Заполните `.env`:
```
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/clinic_db
SECRET_KEY=сгенерируйте-случайную-строку-32-символа
ANTHROPIC_API_KEY=sk-ant-...
```

### 3. Создание базы данных

```bash
# PostgreSQL должен быть установлен и запущен
createdb clinic_db
```

Таблицы создаются автоматически при первом запуске.

### 4. Добавление первой клиники

```bash
python scripts/add_clinic.py
```

Скрипт запросит:
- Название клиники
- Адрес и телефон
- **Telegram Bot Token** (создать у [@BotFather](https://t.me/BotFather))
- **Telegram ID администратора** (узнать у [@userinfobot](https://t.me/userinfobot))
- Пароль для веб-панели

### 5. Запуск

```bash
python main.py
```

Будут запущены одновременно:
- Telegram-боты всех клиник (polling)
- Веб-панель на `http://localhost:8000`
- Планировщик напоминаний (каждые 30 минут)

### 6. Вход в веб-панель

Откройте `http://localhost:8000/login` и введите:
- **ID клиники** (показывается после `add_clinic.py`)
- **Пароль** (заданный при создании)

## Деплой на Railway

1. Создайте проект на [Railway](https://railway.app)
2. Подключите PostgreSQL плагин
3. Добавьте переменные окружения (`DATABASE_URL`, `SECRET_KEY`, `ANTHROPIC_API_KEY`)
4. Задеплойте репозиторий — Railway автоматически запустит `python main.py`
5. После деплоя откройте Railway Shell и выполните:
   ```bash
   python scripts/add_clinic.py
   ```

## Структура проекта

```
clinic-bot/
├── main.py                    # Точка входа
├── app/
│   ├── config.py              # Настройки из .env
│   ├── database.py            # Подключение к БД
│   ├── models.py              # SQLAlchemy модели
│   ├── bot/
│   │   ├── runner.py          # Менеджер нескольких ботов
│   │   ├── keyboards.py       # Клавиатуры Telegram
│   │   ├── notifications.py   # Уведомления администратору
│   │   └── handlers/
│   │       ├── start.py       # /start, /help
│   │       ├── appointment.py # Запись на приём (ConversationHandler)
│   │       ├── my_appointments.py # Мои записи и отмена
│   │       └── ai_assistant.py    # Claude API
│   ├── scheduler/
│   │   └── reminders.py       # Напоминания (APScheduler)
│   └── web/
│       ├── auth.py            # JWT аутентификация
│       ├── main.py            # FastAPI приложение
│       ├── routers/           # Маршруты панели
│       └── templates/         # Bootstrap 5 шаблоны
└── scripts/
    └── add_clinic.py          # Добавление клиники в БД
```

## Добавление новой клиники

```bash
python scripts/add_clinic.py
```

После добавления **перезапустите** приложение — новый бот подхватится автоматически.

## Переменные окружения

| Переменная | Описание | Обязательно |
|---|---|---|
| `DATABASE_URL` | PostgreSQL URL с asyncpg драйвером | ✅ |
| `SECRET_KEY` | Секрет для подписи JWT (мин. 32 символа) | ✅ |
| `ANTHROPIC_API_KEY` | API ключ Anthropic | ✅ |
| `PORT` | Порт веб-панели (default: 8000) | ❌ |
| `ENV` | `development` или `production` | ❌ |

## Модели базы данных

- **Clinic** — клиника с токеном бота, адресом, часами работы
- **Doctor** — врач с расписанием и длительностью слота
- **Appointment** — запись пациента (статусы: scheduled / confirmed / cancelled / completed)
- **Patient** — история пациентов по telegram_id
- **FAQ** — вопросы и ответы для ИИ-ассистента
