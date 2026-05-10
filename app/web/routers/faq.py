"""CRUD для FAQ клиники."""

from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import FAQ, Clinic
from app.web.auth import get_current_clinic_id

router = APIRouter(prefix="/faq")
templates = Jinja2Templates(directory="app/web/templates")


@router.get("", response_class=HTMLResponse)
async def list_faq(request: Request, clinic_id: int = Depends(get_current_clinic_id)):
    async with AsyncSessionLocal() as session:
        clinic = await session.get(Clinic, clinic_id)
        result = await session.execute(
            select(FAQ).where(FAQ.clinic_id == clinic_id).order_by(FAQ.id)
        )
        faq_items = result.scalars().all()

    return templates.TemplateResponse("faq.html", {
        "request": request,
        "clinic": clinic,
        "faq_items": faq_items,
        "active_page": "faq",
    })


@router.post("/add")
async def add_faq(
    question: str = Form(...),
    answer: str = Form(...),
    clinic_id: int = Depends(get_current_clinic_id),
):
    async with AsyncSessionLocal() as session:
        item = FAQ(clinic_id=clinic_id, question=question.strip(), answer=answer.strip())
        session.add(item)
        await session.commit()

    return RedirectResponse("/faq", status_code=302)


@router.post("/{faq_id}/edit")
async def edit_faq(
    faq_id: int,
    question: str = Form(...),
    answer: str = Form(...),
    clinic_id: int = Depends(get_current_clinic_id),
):
    async with AsyncSessionLocal() as session:
        item = await session.get(FAQ, faq_id)
        if item and item.clinic_id == clinic_id:
            item.question = question.strip()
            item.answer = answer.strip()
            await session.commit()

    return RedirectResponse("/faq", status_code=302)


@router.post("/{faq_id}/delete")
async def delete_faq(
    faq_id: int,
    clinic_id: int = Depends(get_current_clinic_id),
):
    async with AsyncSessionLocal() as session:
        item = await session.get(FAQ, faq_id)
        if item and item.clinic_id == clinic_id:
            await session.delete(item)
            await session.commit()

    return RedirectResponse("/faq", status_code=302)
