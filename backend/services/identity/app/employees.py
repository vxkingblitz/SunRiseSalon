import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Employee, LoginSession
from app.security import hash_password, token_hash, verify_password
from app.settings import ENV_FILE

router = APIRouter()
Db = Annotated[Session, Depends(get_db)]
COOKIE = "sunrise_session"
TTL = 12 * 60 * 60


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True)
    auth_cookie_secure: bool = True
    auth_allowed_origins: str = "http://127.0.0.1:5173,http://localhost:5173,https://localhost:8443"
    identity_service_token: SecretStr = SecretStr("")


class Credentials(BaseModel):
    login: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=128)


class NewPassword(BaseModel):
    password: SecretStr = Field(min_length=12, max_length=128)


class PasswordChange(NewPassword):
    current_password: SecretStr = Field(min_length=1, max_length=128)


class NewEmployee(NewPassword):
    login: str = Field(pattern=r"^[A-Za-z0-9._-]{3,64}$")
    display_name: str = Field(min_length=1, max_length=100)
    role: Literal["master", "admin"]

    @field_validator("login")
    @classmethod
    def normalize_login(cls, value: str) -> str:
        return value.lower()

    @field_validator("display_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Укажите имя")
        return value.strip()


def public_user(user: Employee) -> dict[str, str | bool]:
    return {
        "id": str(user.id),
        "login": user.login,
        "display_name": user.display_name,
        "role": user.role,
        "active": user.active,
    }


def check_origin(request: Request) -> None:
    origins = {origin.strip() for origin in AuthSettings().auth_allowed_origins.split(",")}
    if request.headers.get("origin") not in origins:
        raise HTTPException(403, "Запрос не разрешён")


def authenticated(request: Request, db: Db) -> tuple[Employee, LoginSession]:
    token = request.cookies.get(COOKIE, "")
    if not token or len(token) > 128:
        raise HTTPException(401, "Войдите в систему")
    row = db.execute(
        select(Employee, LoginSession)
        .join(LoginSession)
        .where(
            LoginSession.token_hash == token_hash(token),
            LoginSession.expires_at > datetime.now(UTC),
            Employee.active.is_(True),
        )
        .with_for_update()
    ).first()
    if row is None:
        raise HTTPException(401, "Войдите в систему")
    return row[0], row[1]


Auth = Annotated[tuple[Employee, LoginSession], Depends(authenticated)]


def check_mutation(request: Request, auth: tuple[Employee, LoginSession]) -> None:
    check_origin(request)
    if not secrets.compare_digest(
        request.headers.get("x-csrf-token", "").encode(), auth[1].csrf_token.encode()
    ):
        raise HTTPException(403, "Обновите страницу и повторите запрос")


def require_role(user: Employee, *roles: str) -> None:
    if user.role not in roles:
        raise HTTPException(403, "Недостаточно прав")


@router.post("/auth/login")
def login(body: Credentials, request: Request, response: Response, db: Db) -> dict[str, object]:
    check_origin(request)
    user = db.scalars(
        select(Employee).where(Employee.login == body.login.lower()).with_for_update()
    ).first()
    encoded = user.password_hash if user else ("scrypt$131072$8$1$" + "00" * 16 + "$" + "00" * 64)
    valid = verify_password(body.password.get_secret_value(), encoded)
    if user is None or not valid or not user.active:
        raise HTTPException(401, "Неверный логин или пароль")
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            token_hash=token_hash(token),
            user_id=user.id,
            csrf_token=csrf,
            expires_at=datetime.now(UTC) + timedelta(seconds=TTL),
        )
    )
    db.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=TTL,
        path="/api",
        httponly=True,
        secure=AuthSettings().auth_cookie_secure,
        samesite="strict",
    )
    return {"user": public_user(user), "csrf_token": csrf}


@router.get("/auth/me")
def me(auth: Auth) -> dict[str, object]:
    return {"user": public_user(auth[0]), "csrf_token": auth[1].csrf_token}


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, auth: Auth, db: Db) -> None:
    check_mutation(request, auth)
    db.delete(auth[1])
    db.commit()
    response.delete_cookie(
        COOKIE,
        path="/api",
        httponly=True,
        secure=AuthSettings().auth_cookie_secure,
        samesite="strict",
    )


@router.post("/auth/password", status_code=204)
def change_password(body: PasswordChange, request: Request, auth: Auth, db: Db) -> None:
    check_mutation(request, auth)
    if not verify_password(body.current_password.get_secret_value(), auth[0].password_hash):
        raise HTTPException(401, "Неверный текущий пароль")
    set_password(db, auth[0], body.password.get_secret_value())


def set_password(db: Session, user: Employee, password: str) -> None:
    user.password_hash = hash_password(password)
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    db.commit()


@router.get("/users")
def users(
    auth: Auth,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, object]:
    require_role(auth[0], "admin", "owner")
    total = db.scalar(select(func.count()).select_from(Employee))
    rows = db.scalars(
        select(Employee).order_by(Employee.login, Employee.id).limit(limit).offset(offset)
    )
    return {"items": [public_user(user) for user in rows], "total": total}


@router.post("/users", status_code=201)
def create_user(body: NewEmployee, request: Request, auth: Auth, db: Db) -> dict[str, str | bool]:
    check_mutation(request, auth)
    require_role(auth[0], "owner")
    user = Employee(
        login=body.login,
        display_name=body.display_name,
        role=body.role,
        password_hash=hash_password(body.password.get_secret_value()),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Этот логин уже занят") from None
    return public_user(user)


@router.post("/users/{user_id}/password", status_code=204)
def reset_password(user_id: UUID, body: NewPassword, request: Request, auth: Auth, db: Db) -> None:
    check_mutation(request, auth)
    require_role(auth[0], "owner")
    user = db.scalars(select(Employee).where(Employee.id == user_id).with_for_update()).first()
    if user is None:
        raise HTTPException(404, "Сотрудник не найден")
    if user.role == "owner":
        raise HTTPException(403, "Используйте смену собственного пароля")
    set_password(db, user, body.password.get_secret_value())


@router.post("/internal/auth/introspect")
def introspect(request: Request, db: Db) -> dict[str, str | bool]:
    key = AuthSettings().identity_service_token.get_secret_value()
    if len(key) < 32 or not secrets.compare_digest(
        request.headers.get("x-service-token", "").encode(), key.encode()
    ):
        raise HTTPException(403, "Запрос не разрешён")
    user = public_user(authenticated(request, db)[0])
    return {name: value for name, value in user.items() if name != "active"}
