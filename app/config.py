from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    ANTHROPIC_API_KEY: str
    PORT: int = 8000
    ENV: str = "production"

    # Алгоритм подписи JWT
    JWT_ALGORITHM: str = "HS256"
    # Время жизни токена: 8 часов
    JWT_EXPIRE_HOURS: int = 8

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
