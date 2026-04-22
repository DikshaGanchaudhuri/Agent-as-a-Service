from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Dict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )

    # ── Application ───────────────────────────────────────────
    app_name: str = "Agent as a Service"
    app_version: str = "2.0.0"
    app_env: str = "development"

    # ── Ollama / LLM ──────────────────────────────────────────
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    # ── Agent behaviour ───────────────────────────────────────
    max_iterations: int = 10

    # ── CORS ──────────────────────────────────────────────────
    allowed_origins: List[str] = ["*"]

    # ── Logging ───────────────────────────────────────────────
    log_level: str = "INFO"

    # ── Redis ─────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"
    task_ttl_seconds: int = 3600
    stream_ttl_seconds: int = 300
    memory_ttl_seconds: int = 86400

    # ── JWT ───────────────────────────────────────────────────
    jwt_secret_key: str = "9d3b079f09d5aed3bdc0b9d33495c726975040dfdafdb7b4371962b6e4dce022"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    # ── Demo users ────────────────────────────────────────────
    demo_users: str = "admin:secret123,user:password456"

    @property
    def users_dict(self) -> Dict[str, str]:
        """Parse DEMO_USERS env var into {username: password} dict."""
        result = {}
        for pair in self.demo_users.split(","):
            pair = pair.strip()
            if ":" in pair:
                u, p = pair.split(":", 1)
                result[u.strip()] = p.strip()
        return result

    # ── SQLite ────────────────────────────────────────────────
    sqlite_db_path: str = "./demo.db"


settings = Settings()