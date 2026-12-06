from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg2://momsafe:momsafe@localhost:5432/momsafe"
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 8
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cors_origin_regex: str = ""
    admin_email: str = "admin@momsafe.demo"
    admin_password: str = "Admin@12345"
    gemini_api_key: str = ""  # read from GEMINI_API_KEY in backend/.env; never sent to the frontend
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 40.0
    google_client_id: str = ""  # read from GOOGLE_CLIENT_ID in backend/.env
    upload_dir: str = ""  # optional persistent upload directory for production hosting


settings = Settings()
