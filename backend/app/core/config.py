"""应用配置：原子字段 + 计算属性，调用方只依赖计算属性。"""
from functools import lru_cache
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# 启动时把 .env 加载进 os.environ，供直接 os.getenv 的模块（如 ai/detector.py）读取
load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- 应用 ----
    APP_NAME: str = "pet-cat-feces-health-backend"
    APP_ENV: str = "dev"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000

    # ---- 数据库（原子字段）----
    DB_TYPE: str = "sqlite"  # sqlite | mysql
    DB_PATH: str = "./cat_health.db"
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "cat_health"

    # ---- 上传 ----
    UPLOAD_DIR: str = "./storage/uploads"
    MAX_UPLOAD_MB: int = 10

    # ---- CORS ----
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # ---------- 计算属性 ----------
    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def upload_dir_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def database_url(self) -> str:
        if self.DB_TYPE == "mysql":
            return (
                f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}"
                f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
            )
        # sqlite 默认
        return f"sqlite:///{self.DB_PATH}"

    @field_validator("MAX_UPLOAD_MB")
    @classmethod
    def _max_upload_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("MAX_UPLOAD_MB must be positive")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
