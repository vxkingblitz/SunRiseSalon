"""Employee identity and technical API; migrations always run separately."""

import asyncio
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.db import probe_database
from app.employees import router
from app.metrics import install_metrics
from app.settings import load_settings

settings = load_settings()
app = FastAPI(title="SunRiseSalon identity")
install_metrics(app)
app.include_router(router)


@app.middleware("http")
async def private_responses(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    path = request.url.path.removeprefix(request.scope.get("root_path", ""))
    if path.startswith(("/auth/", "/users", "/internal/")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def safe_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail": "Проверьте поля формы"}, status_code=422)


@app.exception_handler(SQLAlchemyError)
async def safe_database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    return JSONResponse({"detail": "Сервис временно недоступен"}, status_code=503)


@app.get("/health/live")
async def live() -> dict[str, str]:
    return {"service": "identity", "status": "alive"}


@app.get("/health/ready")
async def ready() -> JSONResponse:
    try:
        await asyncio.to_thread(probe_database)
    except Exception:
        return JSONResponse({"service": "identity", "status": "not_ready"}, status_code=503)
    return JSONResponse({"service": "identity", "status": "ready"})
