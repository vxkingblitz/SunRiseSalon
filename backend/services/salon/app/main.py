"""Isolated appointment reads and technical API; migrations always run separately."""

import asyncio
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.appointments import router
from app.db import probe_database
from app.metrics import install_metrics
from app.settings import load_settings

settings = load_settings()
app = FastAPI(title="SunRiseSalon salon")
install_metrics(app)
app.include_router(router)


@app.middleware("http")
async def private_responses(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    if "/appointments" in request.url.path:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(SQLAlchemyError)
async def safe_database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    return JSONResponse({"detail": "Сервис временно недоступен"}, status_code=503)


@app.get("/health/live")
async def live() -> dict[str, str]:
    return {"service": "salon", "status": "alive"}


@app.get("/health/ready")
async def ready() -> JSONResponse:
    try:
        await asyncio.to_thread(probe_database)
    except Exception:
        return JSONResponse({"service": "salon", "status": "not_ready"}, status_code=503)
    return JSONResponse({"service": "salon", "status": "lab-red"})
