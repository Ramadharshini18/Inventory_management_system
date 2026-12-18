import os
from urllib.parse import quote_plus
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings supporting Cloud MySQL and zero-config local fallback."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    DB_MODE: str = "auto"  # "mysql", "sqlite", or "auto"
    DATABASE_URL: str = ""
    MYSQL_HOST: str = ""
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = ""
    MYSQL_PASSWORD: str = ""
    MYSQL_DATABASE: str = "inventory_db"
    MYSQL_SSL_CA: str = ""
    SQLITE_PATH: str = "./inventory_local.db"

    JWT_SECRET_KEY: str = "inventory-dev-secret-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    DEFAULT_LOW_STOCK_THRESHOLD: int = 15

    @property
    def has_mysql_credentials(self) -> bool:
        if self.DATABASE_URL.startswith("mysql"):
            return True
        placeholder_hosts = {"", "your-cloud-mysql-host.example.com"}
        return (
            self.MYSQL_HOST not in placeholder_hosts
            and bool(self.MYSQL_USER)
            and bool(self.MYSQL_DATABASE)
        )

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        if self.DB_MODE == "mysql" or (self.DB_MODE == "auto" and self.has_mysql_credentials):
            user = quote_plus(self.MYSQL_USER or "root")
            password = quote_plus(self.MYSQL_PASSWORD or "")
            auth = f"{user}:{password}" if password else user
            return f"mysql+mysqlconnector://{auth}@{self.MYSQL_HOST or 'localhost'}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}"
        abs_sqlite = os.path.abspath(self.SQLITE_PATH).replace("\\", "/")
        return f"sqlite:///{abs_sqlite}"

    @property
    def active_db_backend(self) -> str:
        url = self.sqlalchemy_database_url
        if url.startswith("mysql"):
            return "MySQL"
        return "SQLite (Local Fallback)"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
