"""FastAPI приложение — веб-панель администратора."""

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.web.routers import dashboard, appointments, doctors, faq, settings as settings_router


def create_web_app() -> FastAPI:
    app = FastAPI(title="Clinic Admin Panel", docs_url=None, redoc_url=None)

    # Подключаем роутеры
    app.include_router(settings_router.router)
    app.include_router(dashboard.router)
    app.include_router(appointments.router)
    app.include_router(doctors.router)
    app.include_router(faq.router)

    @app.get("/")
    async def root():
        return RedirectResponse("/dashboard")

    @app.exception_handler(302)
    async def redirect_handler(request: Request, exc):
        return RedirectResponse(exc.headers["Location"])

    return app
