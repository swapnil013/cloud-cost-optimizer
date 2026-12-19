from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api.routes import router
from app.config import settings
from app.db import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "FinOps API-first service: ingest AWS/Azure billing + inventory, detect orphaned "
        "resources, and generate remediation CLI/API commands."
    ),
    lifespan=lifespan,
)

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
static_dir = BASE_DIR / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
app.include_router(router)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "login.html",
        {"app_name": settings.app_name, "version": settings.app_version},
    )


@app.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "signup.html",
        {"app_name": settings.app_name, "version": settings.app_version},
    )


@app.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "forgot_password.html",
        {"app_name": settings.app_name, "version": settings.app_version},
    )


@app.get("/reset-password", response_class=HTMLResponse)
def reset_password_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "reset_password.html",
        {"app_name": settings.app_name, "version": settings.app_version},
    )


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {"app_name": settings.app_name, "version": settings.app_version},
    )


@app.get("/findings/{finding_id}/view", response_class=HTMLResponse)
def finding_view(finding_id: int, request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "finding.html",
        {
            "app_name": settings.app_name,
            "finding_id": finding_id,
            "version": settings.app_version,
        },
    )
