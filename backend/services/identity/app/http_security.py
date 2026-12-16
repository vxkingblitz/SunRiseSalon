"""Same-origin CSRF protection, including pre-login browser contexts."""

import hashlib
import hmac
import secrets
import time

from fastapi import Request, Response

from app.errors import AccessError

COOKIE_PATH = "/api/identity/"
SESSION_COOKIE = "sunrise_session"
CONTEXT_COOKIE = "sunrise_context"


class BrowserSecurity:
    def __init__(self, origins: frozenset[str], secure: bool):
        self.origins = origins
        self.secure = secure
        self.secret = secrets.token_bytes(32)

    def cookie(self, response: Response, name: str, value: str, age: int) -> None:
        response.set_cookie(
            name,
            value,
            max_age=age,
            httponly=True,
            secure=self.secure,
            samesite="strict",
            path=COOKIE_PATH,
        )
        response.headers["Cache-Control"] = "no-store"

    def clear(self, response: Response, name: str) -> None:
        response.delete_cookie(
            name, path=COOKIE_PATH, httponly=True, secure=self.secure, samesite="strict"
        )

    def signature(self, value: str) -> str:
        return hmac.new(self.secret, value.encode(), hashlib.sha256).hexdigest()

    def context(self, response: Response) -> dict[str, str]:
        unsigned = f"{secrets.token_hex(16)}.{int(time.time())}"
        value = unsigned + "." + self.signature(unsigned)
        self.cookie(response, CONTEXT_COOKIE, value, 600)
        return {"csrf_token": self.signature("csrf:" + value)}

    def origin(self, request: Request) -> None:
        if request.headers.get("origin") not in self.origins:
            raise AccessError(403, "invalid_origin")

    def preauth(self, request: Request) -> None:
        self.origin(request)
        value = request.cookies.get(CONTEXT_COOKIE, "")
        try:
            nonce, stamp, signature = value.split(".")
            age = time.time() - int(stamp)
            valid = (
                0 <= age < 600
                and len(nonce) == 32
                and hmac.compare_digest(signature, self.signature(nonce + "." + stamp))
            )
        except (ValueError, TypeError):
            valid = False
        expected = self.signature("csrf:" + value)
        if not valid or not hmac.compare_digest(request.headers.get("x-csrf-token", ""), expected):
            raise AccessError(403, "invalid_csrf")
