from pathlib import Path

from pydantic import SecretStr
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
    # Takes the facts out of what was collected. Haiku tore the two sides of a comparison apart.
    reader_model: str = "sonnet"
    assistant_model: str = "sonnet"
    # Compares scripts of the model above, so it has to be a better one.
    judge_model: str = "opus"

    # Without a key, the pipeline runs to the end with placeholders instead of pictures or a voice.
    muse_api_key: SecretStr = SecretStr("")
    muse_url: str = "https://api.meta.ai/v1"
    muse_image_model: str = "muse-image-2.0"
    muse_video_model: str = "muse-video-2.0"

    gemini_api_key: SecretStr = SecretStr("")
    gemini_url: str = "https://generativelanguage.googleapis.com/v1beta"
    voice_model: str = "gemini-3.8-flash-tts"
    voice_name: str = "Zeno"

    # Monid sells the public data of TikTok for a fraction of a cent per call.
    monid_command: str = "monid"

    # Both run on this machine, and are downloaded when they are first used.
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"

    # whisper.cpp finds out when each word is said. The model is a file such as ggml-small-q5_1.bin.
    whisper_command: str = "whisper-cli"
    whisper_model: Path | None = None

    @property
    def character_dir(self) -> Path:
        """The pictures that define the character. They stay out of the repository."""
        return self.data_dir / "character"

    @property
    def collected_dir(self) -> Path:
        """Answers of paid services, kept so that nothing is paid for twice."""
        return self.data_dir / "collected"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def cta_dir(self) -> Path:
        """The two closing scenes, which are the same files in every episode."""
        return self.data_dir / "cta"


settings = Settings()
