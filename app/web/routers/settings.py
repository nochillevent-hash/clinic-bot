"""Настройки клиники и страница входа."""

from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import Clinic
from app.web.auth import (
    get_current_clinic_id, verify_password, hash_password, create_token,
)

router = APIRouter()
templates = Jinja2Templates(directory="app/web/templates")

DAYS_ORDER = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAYS_LABELS = {
    "mon": "Понедельник", "tue": "Вторник", "wed": "Среда",
    "thu": "Четверг", "fri": "Пятница", "sat": "Суббота", "sun": "Воскресенье",
}


# ─── Вход ────────────────────────────────────────────────────────────────────

@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login")
async def login(
    request: Request,
    clinic_id: int = Form(...),
    password: str = Form(...),
):
    async with AsyncSessionLocal() as session:
        clinic = await session.get(Clinic, clinic_id)

    error = None
    if not clinic:
        error = "Клиника не найдена."
    elif not clinic.admin_password_hash:
        error = "Пароль не установлен. Обратитесь к администратору системы."
    elif not verify_password(password, clinic.admin_password_hash):
        error = "Неверный пароль."

    if error:
        return templates.TemplateResponse("login.html", {"request": request, "error": error})

    token = create_token(clinic.id)
    response = RedirectResponse("/dashboard", status_code=302)
    response.set_cookie(
        "access_token", token,
        httponly=True,
        max_age=3600 * 8,
        samesite="lax",
    )
    return response


@router.get("/logout")
async def logout():
    response = RedirectResponse("/login", status_code=302)
    response.delete_cookie("access_token")
    return response


# ─── Настройки ───────────────────────────────────────────────────────────────

@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, clinic_id: int = Depends(get_current_clinic_id)):
    async with AsyncSessionLocal() as session:
        clinic = await session.get(Clinic, clinic_id)

    return templates.TemplateResponse("settings.html", {
        "request": request,
        "clinic": clinic,
        "days_order": DAYS_ORDER,
        "days_labels": DAYS_LABELS,
        "active_page": "settings",
    })


@router.post("/settings")
async def save_settings(
    request: Request,
    name: str = Form(...),
    address: str = Form(""),
    phone: str = Form(""),
    admin_telegram_id: str = Form(""),
    new_password: str = Form(""),
    # Часы работы: ключи вида wh_mon_start, wh_mon_end и т.д.
    clinic_id: int = Depends(get_current_clinic_id),
):
    form_data = await request.form()

    # Собираем рабочие часы из формы
    working_hours: dict[str, str] = {}
    for day in DAYS_ORDER:
        start = form_data.get(f"wh_{day}_start", "")
        end = form_data.get(f"wh_{day}_end", "")
        enabled = form_data.get(f"wh_{day}_enabled", "")
        if enabled and start and end:
            working_hours[day] = f"{start}-{end}"

    async with AsyncSessionLocal() as session:
        clinic = await session.get(Clinic, clinic_id)
        clinic.name = name.strip()
        clinic.address = address.strip() or None
        clinic.phone = phone.strip() or None

        if admin_telegram_id.strip().isdigit():
            clinic.admin_telegram_id = int(admin_telegram_id.strip())

        clinic.working_hours = working_hours

        if new_password.strip():
            clinic.admin_password_hash = hash_password(new_password.strip())

        await session.commit()

    return RedirectResponse("/settings?saved=1", status_code=302)
