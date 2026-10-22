"""Bounded identity introspection, without redirects or cached authorization."""

import json
from typing import Any, Literal, TypedDict
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, build_opener
from urllib.request import Request as HttpRequest
from uuid import UUID

from fastapi import HTTPException, Request
from pydantic import BaseModel, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.settings import ENV_FILE


class IdentitySettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True)
    identity_url: str = "http://127.0.0.1:8001"
    identity_service_token: SecretStr = SecretStr("")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


opener = build_opener(NoRedirect())


class Profile(BaseModel):
    id: UUID
    role: Literal["master", "admin", "owner"]
    login: str
    display_name: str


class UserProfile(TypedDict):
    id: UUID
    role: str
    login: str
    display_name: str


def current_user(request: Request) -> UserProfile:
    token = request.cookies.get("sunrise_session", "")
    if not token or len(token) > 128 or not token.isascii() or any(c in token for c in "\r\n;"):
        raise HTTPException(401, "Войдите в систему")
    settings = IdentitySettings()
    key = settings.identity_service_token.get_secret_value()
    if len(key) < 32:
        raise HTTPException(503, "Сервис авторизации временно недоступен")
    outbound = HttpRequest(
        settings.identity_url.rstrip("/") + "/internal/auth/introspect",
        data=b"",
        method="POST",
        headers={"Cookie": f"sunrise_session={token}", "X-Service-Token": key},
    )
    try:
        with opener.open(outbound, timeout=2) as response:
            profile = Profile.model_validate(json.loads(response.read(8193)))
    except HTTPError as error:
        if error.code == 401:
            raise HTTPException(401, "Войдите в систему") from None
        raise HTTPException(503, "Сервис авторизации временно недоступен") from None
    except (URLError, OSError, ValueError, ValidationError):
        raise HTTPException(503, "Сервис авторизации временно недоступен") from None
    return {
        "id": profile.id,
        "role": profile.role,
        "login": profile.login,
        "display_name": profile.display_name,
    }
