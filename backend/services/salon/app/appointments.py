from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.identity import UserProfile, current_user
from app.models import Appointment, MasterRef

router = APIRouter()
Db = Annotated[Session, Depends(get_db)]
User = Annotated[UserProfile, Depends(current_user)]
SALON_TZ = timezone(timedelta(hours=3))


def authorized_query(user: UserProfile) -> Select[tuple[Appointment, MasterRef]]:
    query = select(Appointment, MasterRef).join(MasterRef)
    if user["role"] == "master":
        query = query.where(MasterRef.identity_id == user["id"])
    return query


def public_appointment(appointment: Appointment, master: MasterRef) -> dict[str, str]:
    def utc(value: datetime) -> str:
        return (value if value.tzinfo else value.replace(tzinfo=UTC)).astimezone(UTC).isoformat()

    return {
        "id": str(appointment.id),
        "master_id": str(master.identity_id),
        "client_name": appointment.client_name,
        "service_name": appointment.service_name,
        "starts_at": utc(appointment.starts_at),
        "ends_at": utc(appointment.ends_at),
    }


@router.get("/appointments")
def appointments(
    user: User,
    db: Db,
    day: Annotated[date | None, Query(alias="date")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, object]:
    day = day or datetime.now(SALON_TZ).date()
    start = datetime.combine(day, time.min, tzinfo=SALON_TZ).astimezone(UTC)
    end = start + timedelta(days=1)
    query = authorized_query(user).where(Appointment.starts_at < end, Appointment.ends_at > start)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(
        query.order_by(Appointment.starts_at, Appointment.id).limit(limit).offset(offset)
    )
    return {"items": [public_appointment(a, m) for a, m in rows], "total": total}


@router.get("/appointments/{appointment_id}")
def appointment(appointment_id: UUID, user: User, db: Db) -> dict[str, str]:
    row = db.execute(authorized_query(user).where(Appointment.id == appointment_id)).first()
    if row is None:
        raise HTTPException(404, "Запись не найдена")
    return public_appointment(row[0], row[1])
