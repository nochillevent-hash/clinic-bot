"""Страница всех записей с фильтрами."""

from datetime import date, datetime
from typing import Optional
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload

from app.database import AsyncSessionLocal
from app.models import Appointment, Doctor, Clinic
from app.web.auth import get_current_clinic_id

router = APIRouter(prefix="/appointments")
templates = Jinja2Templates(directory="app/web/templates")


@router.get("", response_class=HTMLResponse)
async def list_appointments(
    request: Request,
    clinic_id: int = Depends(get_current_clinic_id),
    filter_date: Optional[str] = None,
    filter_doctor: Optional[int] = None,
    filter_status: Optional[str] = None,
):
    async with AsyncSessionLocal() as session:
        clinic = await session.get(Clinic, clinic_id)

        # Фильтры
        conditions = [Appointment.clinic_id == clinic_id]
        if filter_date:
            try:
                d = date.fromisoformat(filter_date)
                conditions.append(
                    and_(
                        Appointment.appointment_datetime >= datetime.combine(d, datetime.min.time()),
                        Appointment.appointment_datetime < datetime.combine(d, datetime.max.time()),
                    )
                )
            except ValueError:
                pass
        if filter_doctor:
            conditions.append(Appointment.doctor_id == filter_doctor)
        if filter_status:
            conditions.append(Appointment.status == filter_status)

        result = await session.execute(
            select(Appointment)
            .options(selectinload(Appointment.doctor))
            .where(and_(*conditions))
            .order_by(Appointment.appointment_datetime.desc())
            .limit(200)
        )
        appointments = result.scalars().all()

        # Список врачей для фильтра
        dr_result = await session.execute(
            select(Doctor).where(Doctor.clinic_id == clinic_id)
        )
        doctors = dr_result.scalars().all()

    return templates.TemplateResponse("appointments.html", {
        "request": request,
        "clinic": clinic,
        "appointments": appointments,
        "doctors": doctors,
        "filter_date": filter_date or "",
        "filter_doctor": filter_doctor,
        "filter_status": filter_status or "",
        "active_page": "appointments",
    })


@router.post("/{appointment_id}/status")
async def update_status(
    appointment_id: int,
    status: str = Form(...),
    clinic_id: int = Depends(get_current_clinic_id),
):
    """Обновляет статус записи (из веб-панели)."""
    allowed_statuses = {"scheduled", "confirmed", "cancelled", "completed"}
    if status not in allowed_statuses:
        return RedirectResponse("/appointments", status_code=302)

    async with AsyncSessionLocal() as session:
        appt = await session.get(Appointment, appointment_id)
        if appt and appt.clinic_id == clinic_id:
            appt.status = status
            await session.commit()

    return RedirectResponse("/appointments", status_code=302)
