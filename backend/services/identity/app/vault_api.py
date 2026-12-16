"""Vault endpoints remain accessible while ordinary access is closed."""

from typing import Literal

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.accounts import AccountStore
from app.errors import AccessError
from app.http_security import BrowserSecurity
from app.models import VaultState


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class PhraseBody(Body):
    phrase: str = Field(min_length=1, max_length=1024, repr=False)


class InitializeBody(PhraseBody):
    confirmation: str = Field(max_length=1024, repr=False)


class ReconcileBody(PhraseBody):
    confirmation: Literal[True]


def install_vault_api(app: FastAPI, store: AccountStore, security: BrowserSecurity) -> None:
    @app.exception_handler(AccessError)
    async def access_error(request: Request, error: AccessError) -> JSONResponse:
        data: dict[str, str | int] = {"code": error.code, "detail": error.code}
        headers = {"Cache-Control": "no-store"}
        if error.retry_after:
            data["retry_after"] = error.retry_after
            headers["Retry-After"] = str(error.retry_after)
        return JSONResponse(data, status_code=error.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"code": "invalid_request", "detail": "invalid_request"},
            status_code=422,
            headers={"Cache-Control": "no-store"},
        )

    @app.exception_handler(ValueError)
    async def policy_error(request: Request, error: ValueError) -> JSONResponse:
        allowed = {
            "invalid_login",
            "password_length",
            "password_whitespace",
            "password_repetition",
            "invalid_phrase",
        }
        code = str(error) if str(error) in allowed else "invalid_request"
        return JSONResponse(
            {"code": code, "detail": code}, status_code=422, headers={"Cache-Control": "no-store"}
        )

    @app.get("/auth/context")
    def context(response: Response) -> dict[str, str]:
        return security.context(response)

    @app.get("/vault/status")
    def status(response: Response) -> dict[str, str | int]:
        response.headers["Cache-Control"] = "no-store"
        remaining = 0
        with store.lock:
            if store.owner is not None:
                try:
                    with Session(store.engine) as session:
                        meta = session.get(VaultState, 1)
                        if meta is not None and meta.unlock_blocked_until is not None:
                            remaining = max(
                                0,
                                int((meta.unlock_blocked_until - store.clock()).total_seconds())
                                + 1,
                            )
                except Exception:
                    return {"state": "unavailable", "retry_after": 0}
        return {"state": store.state, "retry_after": remaining}

    @app.post("/vault/initialize", status_code=204)
    def initialize(body: InitializeBody, request: Request) -> Response:
        security.preauth(request)
        store.initialize(body.phrase, body.confirmation)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post("/vault/unlock", status_code=204)
    def unlock(body: PhraseBody, request: Request) -> Response:
        security.preauth(request)
        store.unlock(body.phrase)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post("/vault/reconcile", status_code=204)
    def reconcile(body: ReconcileBody, request: Request) -> Response:
        security.preauth(request)
        store.reconcile(body.phrase, body.confirmation)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
