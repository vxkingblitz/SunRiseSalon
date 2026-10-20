"""Technical API only; migrations are always run separately."""

import asyncio

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.db import probe_database
from app.metrics import install_metrics
from app.settings import load_settings

settings = load_settings()
app = FastAPI(title="SunRiseSalon salon")
install_metrics(app)


@app.get("/health/live")
async def live() -> dict[str, str]:
    return {"service": "salon", "status": "alive"}


@app.get("/health/ready")
async def ready() -> JSONResponse:
    try:
        await asyncio.to_thread(probe_database)
    except Exception:
        return JSONResponse({"service": "salon", "status": "not_ready"}, status_code=503)
    return JSONResponse({"service": "salon", "status": "ready"})
