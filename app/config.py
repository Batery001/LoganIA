from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    whatsapp_verify_token: str = ""
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_allow_unsigned_webhooks: bool = False

    ollama_model: str = "llama3.2"
    ollama_base_url: str = "http://127.0.0.1:11434"

    default_projects_dir: Path = Path.home() / "Desktop"
    chroma_path: Path = Path("./chroma_data")

    whatsapp_api_version: str = "v21.0"

    # Búsqueda web (DuckDuckGo, sin API key). Desactiva con false si no quieres tráfico saliente.
    web_search_enabled: bool = True
    web_search_max_results: int = 5


settings = Settings()
