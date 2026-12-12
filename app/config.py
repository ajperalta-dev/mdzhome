from functools import lru_cache
from urllib.parse import urlsplit
from typing import Literal

from pydantic import SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    database_url: SecretStr
    admin_username: str
    admin_password_hash: SecretStr
    session_secret: SecretStr
    environment: str = 'production'
    public_url: str
    session_hours: int = 24
    scraper_user_agent: str = 'MDZHome/0.1 (personal property search)'
    scraper_proxy_url: SecretStr | None = None
    rem_proxy_url: SecretStr | None = None
    calle_proxy_url: SecretStr | None = None
    scraper_delay_seconds: float = 2.0
    scraper_max_pages: int = 20
    scraper_max_listings: int = 300
    enabled_sources: str = 'rem,calle'
    worker_poll_seconds: int = 5
    cron_secret: SecretStr | None = None
    worker_database_url: SecretStr | None = None
    migration_database_url: SecretStr | None = None
    db_pool_mode: Literal['null', 'queue'] = 'null'
    db_pool_size: int = 2
    vercel_env: str | None = None

    @model_validator(mode='after')
    def validate_config(self):
        if self.environment not in ('development', 'test', 'production'):
            raise ValueError('ENVIRONMENT debe ser development, test o production')
        if not 1 <= len(self.admin_username) <= 100 or len(self.session_secret.get_secret_value()) < 32:
            raise ValueError('Configurar usuario y SESSION_SECRET de al menos 32 caracteres')
        if not self.admin_password_hash.get_secret_value().startswith('$argon2id$'):
            raise ValueError('ADMIN_PASSWORD_HASH debe ser un hash Argon2id')
        parsed = urlsplit(self.public_url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment:
            raise ValueError('PUBLIC_URL debe ser un origen sin ruta')
        if self.environment == 'production' and parsed.scheme != 'https':
            raise ValueError('Producción requiere PUBLIC_URL con HTTPS')
        if not 1 <= self.session_hours <= 168 or self.scraper_delay_seconds < 1:
            raise ValueError('Sesión entre 1 y 168 horas; pausa mínima de scraping de 1 segundo')
        if self.scraper_max_pages < 1 or self.scraper_max_listings < 1 or self.worker_poll_seconds < 1:
            raise ValueError('Los límites y el intervalo del worker deben ser positivos')
        if set(self.enabled_sources.split(',')) - {'rem', 'calle'}:
            raise ValueError('ENABLED_SOURCES sólo admite rem,calle')
        if not 1 <= self.db_pool_size <= 10:
            raise ValueError('DB_POOL_SIZE debe estar entre 1 y 10')
        if self.cron_secret is not None:
            secret = self.cron_secret.get_secret_value()
            if len(secret) < 32 or not secret.isascii() or any(c.isspace() for c in secret):
                raise ValueError('CRON_SECRET necesita al menos 32 caracteres ASCII sin espacios')
        if self.vercel_env == 'production' and (self.worker_database_url is None or self.cron_secret is None):
            raise ValueError('Vercel Production requiere WORKER_DATABASE_URL directa y CRON_SECRET')
        self.db_url, self.worker_db_url, self.migration_db_url
        return self

    @property
    def db_url(self) -> str:
        return self.postgres_url(self.database_url)

    @property
    def worker_db_url(self) -> str:
        return self.postgres_url(self.worker_database_url or self.database_url)

    @property
    def migration_db_url(self) -> str:
        return self.postgres_url(self.migration_database_url or self.worker_database_url or self.database_url)

    @staticmethod
    def postgres_url(secret: SecretStr) -> str:
        value = secret.get_secret_value()
        for prefix in ('postgres://', 'postgresql://'):
            if value.startswith(prefix):
                value = value.replace(prefix, 'postgresql+psycopg://', 1)
        if not value.startswith('postgresql+psycopg://'):
            raise ValueError('Se requiere PostgreSQL con psycopg')
        return value


@lru_cache
def settings() -> Settings:
    try:
        return Settings()
    except ValidationError:
        # Los errores de Pydantic pueden incluir valores crudos del entorno.
        raise RuntimeError('Configuración inválida: revisá las variables requeridas, el hash Argon2id, PostgreSQL y PUBLIC_URL/HTTPS.') from None
