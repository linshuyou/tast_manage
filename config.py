from pydantic_settings import BaseSettings
from typing import Optional, Union
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


class Settings(BaseSettings):
    DATABASE_URL: str = "mysql+aiomysql://root:rootpassword@localhost:3306/task_management?charset=utf8mb4"
    SECRET_KEY: str = "task-management-secret-key-2024"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    TIMEZONE: str = "Asia/Shanghai"

    class Config:
        env_file = ".env"


settings = Settings()


def now_aware() -> datetime:
    return datetime.now(timezone.utc)


def now_local() -> datetime:
    return datetime.now(ZoneInfo(settings.TIMEZONE))


def parse_datetime_tz(value: Union[str, datetime, None]) -> datetime:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=ZoneInfo(settings.TIMEZONE))
        return value
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=ZoneInfo(settings.TIMEZONE))
            return parsed
        except:
            return None
    return None
