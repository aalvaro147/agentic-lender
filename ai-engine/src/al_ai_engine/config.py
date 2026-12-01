"""Application-level settings (env / .env). Engine wiring lives in service.py."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    mock_mode: bool = True
    log_level: str = "info"
    avm_enabled: bool = True
    avm_model_dir: str = "models"        # parent dir; version is appended
    avm_version: str = "avm-0.2"
    avm_required: bool = False

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    def engine_settings(self):
        """Translate into the engine's own Settings without duplicating defaults."""
        from .service import Settings as EngineSettings

        return EngineSettings(
            model_dir=self.avm_model_dir,
            version=self.avm_version,
            enabled=self.avm_enabled,
            required=self.avm_required,
        )


settings = Settings()