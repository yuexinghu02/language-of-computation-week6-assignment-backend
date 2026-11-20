"""Settings, read from environment variables or a .env file."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_user: str = "books"
    postgres_password: str = "books"
    postgres_db: str = "books"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Set DATABASE_URL to override the URL built from the values above.
    database_url: str | None = None

    # Browser pages from these origins may call the API. The default allows a
    # frontend dev server on localhost or 127.0.0.1 at any port.
    cors_origin_regex: str = r"^http://(localhost|127\.0\.0\.1)(:\d+)?$"

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            # pg8000 is a pure-Python driver, so it installs on any machine,
            # including Windows on ARM where psycopg has no prebuilt wheels.
            f"postgresql+pg8000://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
