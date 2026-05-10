"""CRUD для врачей и их расписания."""

import json
from typing import Optional
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import Doctor, Clinic
from app.web.auth import get_current_clinic_id

router = APIRouter(prefix="/doctors")
templates = Jinja2Templates(directory="app/web/templates")


@router.get("", response_class=HTMLResponse)
async def list_doctors(request: Request, clinic_id: int = Depends(get_current_clinic_id)):
    async with AsyncSessionLocal() as session:
        clinic = await session.get(Clinic, clinic_id)
        result = await session.execute(
            select(Doctor).where(Doctor.clinic_id == clinic_id)
        )
        doctors = result.scalars().all()

    return templates.TemplateResponse("doctors.html", {
        "request": request,
        "clinic": clinic,
        "doctors": doctors,
        "active_page": "doctors",
    })


@router.post("/add")
async def add_doctor(
    request: Request,
    name: str = Form(...),
    specialization: str = Form(""),
    working_days: list[str] = Form(default=[]),
    start_time: str = Form("09:00"),
    end_time: str = Form("17:00"),
    slot_duration: int = Form(30),
    clinic_id: int = Depends(get_current_clinic_id),
):
    async with AsyncSessionLocal() as session:
        doctor = Doctor(
            clinic_id=clinic_id,
            name=name.strip(),
            specialization=specialization.strip() or None,
            working_days=working_days,
            working_hours={"start": start_time, "end": end_time},
            slot_duration_minutes=slot_duration,
        )
        session.add(doctor)
        await session.commit()

    return RedirectResponse("/doctors", status_code=302)


@router.post("/{doctor_id}/edit")
async def edit_doctor(
    doctor_id: int,
    name: str = Form(...),
    specialization: str = Form(""),
    working_days: list[str] = Form(default=[]),
    start_time: str = Form("09:00"),
    end_time: str = Form("17:00"),
    slot_duration: int = Form(30),
    clinic_id: int = Depends(get_current_clinic_id),
):
    async with AsyncSessionLocal() as session:
        doctor = await session.get(Doctor, doctor_id)
        if doctor and doctor.clinic_id == clinic_id:
            doctor.name = name.strip()
            doctor.specialization = specialization.strip() or None
            doctor.working_days = working_days
            doctor.working_hours = {"start": start_time, "end": end_time}
            doctor.slot_duration_minutes = slot_duration
            await session.commit()

    return RedirectResponse("/doctors", status_code=302)


@router.post("/{doctor_id}/delete")
async def delete_doctor(
    doctor_id: int,
    clinic_id: int = Depends(get_current_clinic_id),
):
    async with AsyncSessionLocal() as session:
        doctor = await session.get(Doctor, doctor_id)
        if doctor and doctor.clinic_id == clinic_id:
            await session.delete(doctor)
            await session.commit()

    return RedirectResponse("/doctors", status_code=302)
