"""
Configuração central da API, carregada do ambiente (.env).

Usamos pydantic-settings para:
  - validar tipos na inicialização (falha cedo se algo estiver errado);
  - ter um único ponto de verdade para segredos e parâmetros;
  - evitar os.environ espalhado pelo código.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Lê do ambiente; em dev o docker-compose injeta via env_file=.env.
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Banco ---
    DATABASE_URL: str = "postgresql+psycopg2://ponto:ponto@localhost:5432/ponto_facial"

    # --- JWT (login do RH) ---
    JWT_SECRET: str = "dev-inseguro-troque"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    # --- Token de dispositivo (servidor local -> API) ---
    DEVICE_API_TOKEN: str = "dev-device-token-troque"

    # --- CORS ---
    CORS_ORIGINS: str = "http://localhost:3000"

    # --- Reconhecimento facial ---
    DEEPFACE_MODEL: str = "Facenet"
    DEEPFACE_DETECTOR: str = "opencv"

    # --- Regras de negócio / conformidade ---
    MIN_INTERVAL_MINUTES: int = 5
    RECOGNITION_MIN_CONFIDENCE: float = 0.70
    BIOMETRIC_RETENTION_DAYS: int = 30
    TZ: str = "America/Sao_Paulo"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Singleton em cache — evita reparsear o ambiente a cada request."""
    return Settings()


settings = get_settings()
