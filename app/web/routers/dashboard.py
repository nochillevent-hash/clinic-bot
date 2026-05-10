"""Главная страница — записи на сегодня/завтра и статистика."""

from datetime import datetime, date, timedelta
from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func, and_

from app.database import AsyncSessionLocal
from app.models import Appointment, Doctor, Clinic
from app.web.auth import get_current_clinic_id

router = APIRouter()
templates = Jinja2Templates(directory="app/web/templates")


@router.get("/", response_class=HTMLResponse)
@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, clinic_id: int = Depends(get_current_clinic_id)):
    today = date.today()
    tomorrow = today + timedelta(days=1)

    async with AsyncSessionLocal() as session:
        clinic = await session.get(Clinic, clinic_id)

        # Записи на сегодня
        result = await session.execute(
            select(Appointment)
            .where(
                and_(
                    Appointment.clinic_id == clinic_id,
                    func.date(Appointment.appointment_datetime) == today,
                    Appointment.status.in_(["scheduled", "confirmed"]),
                )
            )
            .order_by(Appointment.appointment_datetime)
        )
        today_appointments = result.scalars().all()

        # Записи на завтра
        result = await session.execute(
            select(Appointment)
            .where(
                and_(
                    Appointment.clinic_id == clinic_id,
                    func.date(Appointment.appointment_datetime) == tomorrow,
                    Appointment.status.in_(["scheduled", "confirmed"]),
                )
            )
            .order_by(Appointment.appointment_datetime)
        )
        tomorrow_appointments = result.scalars().all()

        # Подгружаем врачей для отображения
        doctor_ids = {a.doctor_id for a in today_appointments + tomorrow_appointments}
        doctors_map: dict[int, Doctor] = {}
        for did in doctor_ids:
            doctors_map[did] = await session.get(Doctor, did)

        # Статистика за текущий месяц
        month_start = today.replace(day=1)
        stats_result = await session.execute(
            select(Appointment.status, func.count(Appointment.id))
            .where(
                and_(
                    Appointment.clinic_id == clinic_id,
                    Appointment.appointment_datetime >= datetime.combine(month_start, datetime.min.time()),
                )
            )
            .group_by(Appointment.status)
        )
        stats_raw = dict(stats_result.all())

    stats = {
        "total": sum(stats_raw.values()),
        "scheduled": stats_raw.get("scheduled", 0) + stats_raw.get("confirmed", 0),
        "cancelled": stats_raw.get("cancelled", 0),
        "completed": stats_raw.get("completed", 0),
    }

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "clinic": clinic,
        "today": today,
        "tomorrow": tomorrow,
        "today_appointments": today_appointments,
        "tomorrow_appointments": tomorrow_appointments,
        "doctors_map": doctors_map,
        "stats": stats,
        "active_page": "dashboard",
    })
