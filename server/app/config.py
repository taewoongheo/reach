from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY = Path(__file__).resolve().parents[2]
WEB = REPOSITORY / "web"


class Settings(BaseSettings):
    """Values that differ between machines. Each one can be set as an environment variable."""

    model_config = SettingsConfigDict(env_file=REPOSITORY / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://reach:reach@localhost:5432/reach"
    api_url: str = "http://localhost:8000"
    web_url: str = "http://localhost:3000"

    # Uploaded media and rendered videos.
    data_dir: Path = REPOSITORY / "data"

    claude_command: str = "claude"
    planner_model: str = "sonnet"
    assistant_model: str = "sonnet"


settings = Settings()
