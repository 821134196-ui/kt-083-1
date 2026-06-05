"""配置数据模型定义."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class PlatformConfig(BaseModel):
    """单个平台的配置."""
    enabled: bool = True
    rate_limit_per_hour: int = Field(default=30, ge=1, description="每小时请求数上限")
    max_retries: int = Field(default=3, ge=0, description="最大重试次数")
    retry_backoff_factor: float = Field(default=2.0, ge=1.0, description="重试退避因子")
    extra: Dict[str, Any] = Field(default_factory=dict, description="平台额外配置")


class SchedulerConfig(BaseModel):
    """调度器配置."""
    timezone: str = "Asia/Shanghai"
    max_concurrent_publishes: int = Field(default=3, ge=1, description="最大并发发布数")
    poll_interval_seconds: int = Field(default=60, ge=5, description="轮询间隔秒数")
    enable_best_time_suggestion: bool = True
    best_time_hours: List[int] = Field(default_factory=lambda: [8, 12, 18, 21])


class DatabaseConfig(BaseModel):
    """数据库配置."""
    url: str = "sqlite:///./data/post_bot.db"
    echo: bool = False


class RetryConfig(BaseModel):
    """重试策略配置."""
    max_attempts: int = Field(default=5, ge=1)
    initial_delay_seconds: float = Field(default=5.0, ge=0.1)
    max_delay_seconds: float = Field(default=300.0, ge=1.0)
    backoff_multiplier: float = Field(default=2.0, ge=1.0)
    jitter: bool = True


class AnalyticsConfig(BaseModel):
    """数据分析配置."""
    enabled: bool = True
    data_retention_days: int = Field(default=90, ge=1)
    fetch_interval_minutes: int = Field(default=30, ge=5)


class LoggingConfig(BaseModel):
    """日志配置."""
    level: str = "INFO"
    file: Optional[str] = "./logs/post_bot.log"
    max_bytes: int = 10 * 1024 * 1024
    backup_count: int = 5


class EncryptionConfig(BaseModel):
    """加密配置."""
    key_file: str = "./data/.encryption_key"
    algorithm: str = "fernet"


class AppConfig(BaseModel):
    """应用根配置."""
    data_dir: Path = Path("./data")
    log_dir: Path = Path("./logs")
    encryption: EncryptionConfig = Field(default_factory=EncryptionConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig)
    retry: RetryConfig = Field(default_factory=RetryConfig)
    analytics: AnalyticsConfig = Field(default_factory=AnalyticsConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    platforms: Dict[str, PlatformConfig] = Field(default_factory=dict)

    def ensure_directories(self) -> None:
        """确保必要的目录存在."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        if self.logging.file:
            Path(self.logging.file).parent.mkdir(parents=True, exist_ok=True)
