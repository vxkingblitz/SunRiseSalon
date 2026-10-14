"""Separate broker-only worker; no application tasks or result backend."""

from urllib.parse import urlsplit

from celery import Celery  # type: ignore[import-untyped]  # Celery ships no typing metadata.
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.settings import ENV_FILE


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", hide_input_in_errors=True)
    celery_broker_url: SecretStr


def load_broker() -> str:
    try:
        settings = WorkerSettings(_env_file=ENV_FILE)  # type: ignore[call-arg]
        raw = settings.celery_broker_url.get_secret_value()
        url = urlsplit(raw)
        if (
            url.scheme != "redis"
            or not url.hostname
            or not 1 <= (url.port or 6379) <= 65535
            or not url.path.startswith("/")
            or not url.path[1:].isdigit()
            or url.query
            or url.fragment
        ):
            raise ValueError
        return raw
    except Exception:
        raise ValueError("Invalid broker configuration: check CELERY_BROKER_URL") from None


celery_app = Celery("salon", broker=load_broker())
celery_app.conf.update(
    task_default_queue="salon",
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    broker_connection_max_retries=10,
    broker_connection_timeout=3,
    result_backend=None,
)
