"""Settings from backend/.env (and the environment), with defaults for a local setup."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent

AGENTS = ("router", "planner", "architect", "coder", "fixer", "responder")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    anthropic_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    openai_compatible_base_url: str = "http://localhost:1234/v1"
    # Ollama context window (prompt + reply, in tokens). Bigger = more RAM: on a 7B model
    # 8192 needs ~0.45 GB extra, 32768 ~1.8 GB.
    ollama_num_ctx: int = 8192

    default_model: str = "ollama:qwen2.5-coder:14b"
    router_model: str = ""
    planner_model: str = ""
    architect_model: str = ""
    coder_model: str = ""
    fixer_model: str = ""
    responder_model: str = ""

    workspace_dir: Path = BACKEND_DIR / "workspace"
    database_url: str = f"sqlite:///{BACKEND_DIR / 'forge.db'}"
    template_dir: Path = BACKEND_DIR / "templates" / "react-vite"

    preview_port_start: int = 5200
    preview_port_end: int = 5299
    preview_idle_minutes: int = 15

    max_fix_rounds: int = 3

    log_level: str = "INFO"
    log_dir: Path = BACKEND_DIR / "logs"
    log_llm_io: bool = False  # also write full prompts/responses to logs/llm_io.log
    build_timeout_seconds: int = 120

    def agent_default(self, agent: str) -> str:
        """The agent's own model (ROUTER_MODEL…) or, when unset, DEFAULT_MODEL."""
        return getattr(self, f"{agent}_model", "") or self.default_model


@lru_cache
def get_settings() -> Settings:
    """Read once. Relative folders in .env are relative to backend/, wherever Forge starts."""
    settings = Settings()
    if not settings.workspace_dir.is_absolute():
        settings.workspace_dir = (BACKEND_DIR / settings.workspace_dir).resolve()
    settings.workspace_dir.mkdir(parents=True, exist_ok=True)
    if not settings.log_dir.is_absolute():
        settings.log_dir = (BACKEND_DIR / settings.log_dir).resolve()
    return settings
