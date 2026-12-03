"""配置集中管理。

读取优先级：系统环境变量 > .env 文件。
外部依赖的参数（数据库、大模型、端口）全部集中在这里，
避免散落到各模块——配置分散是后期维护的主要痛点。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# 项目根目录：本文件是 app/core/config.py，向上两级即项目根
BASE_DIR = Path(__file__).resolve().parents[2]

# override=False：已存在的系统环境变量优先，不会被 .env 覆盖
# 这样 .env 里只写数据库密码，API Key 继续走系统环境变量也能正常工作
load_dotenv(BASE_DIR / ".env", override=False)


def _str(key: str, default: str = "") -> str:
    value = os.getenv(key)
    return default if value is None else value.strip()


def _int(key: str, default: int) -> int:
    raw = os.getenv(key)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"配置项 {key} 需要是整数，实际拿到: {raw!r}") from exc


def _bool(key: str, default: bool) -> bool:
    raw = os.getenv(key)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on", "y"}


@dataclass(frozen=True)
class DBSettings:
    """数据库连接配置。"""

    host: str = field(default_factory=lambda: _str("DB_HOST", "47.99.120.222"))
    port: int = field(default_factory=lambda: _int("DB_PORT", 3306))
    name: str = field(default_factory=lambda: _str("DB_NAME", "intelligent_query_system"))
    user: str = field(default_factory=lambda: _str("DB_USER", "lzj"))
    password: str = field(default_factory=lambda: _str("DB_PASSWORD"))
    pool_size: int = field(default_factory=lambda: _int("DB_POOL_SIZE", 5))
    pool_timeout: int = field(default_factory=lambda: _int("DB_POOL_TIMEOUT", 10))

    def masked_dsn(self) -> str:
        """脱敏连接串，用于打日志。密码绝不能出现在日志里。"""
        return f"mysql://{self.user}:***@{self.host}:{self.port}/{self.name}"


@dataclass(frozen=True)
class LLMSettings:
    """大模型配置（DeepSeek，OpenAI 兼容接口）。"""

    api_key: str = field(default_factory=lambda: _str("DEEPSEEK_API_KEY"))
    base_url: str = field(default_factory=lambda: _str("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
    model: str = field(default_factory=lambda: _str("DEEPSEEK_MODEL", "deepseek-chat"))
    timeout_seconds: int = field(default_factory=lambda: _int("LLM_TIMEOUT_SECONDS", 60))
    max_retries: int = field(default_factory=lambda: _int("LLM_MAX_RETRIES", 1))
    # 本机系统代理会导致 DeepSeek TLS 握手失败，默认直连
    use_proxy: bool = field(default_factory=lambda: _bool("LLM_USE_PROXY", False))

    @property
    def configured(self) -> bool:
        """是否配置了 API Key。上层据此决定走正常流程还是降级提示。"""
        return bool(self.api_key)


@dataclass(frozen=True)
class QuerySettings:
    """查询执行与结果展示的安全参数。"""

    max_result_rows: int = field(default_factory=lambda: _int("MAX_RESULT_ROWS", 1000))
    timeout_seconds: int = field(default_factory=lambda: _int("QUERY_TIMEOUT_SECONDS", 30))


@dataclass(frozen=True)
class AppSettings:
    """服务自身配置。"""

    host: str = field(default_factory=lambda: _str("APP_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _int("APP_PORT", 8000))
    log_level: str = field(default_factory=lambda: _str("LOG_LEVEL", "INFO").upper())


@dataclass(frozen=True)
class Settings:
    db: DBSettings = field(default_factory=DBSettings)
    llm: LLMSettings = field(default_factory=LLMSettings)
    query: QuerySettings = field(default_factory=QuerySettings)
    app: AppSettings = field(default_factory=AppSettings)
    base_dir: Path = BASE_DIR


settings = Settings()

__all__ = [
    "BASE_DIR", "DBSettings", "LLMSettings", "QuerySettings",
    "AppSettings", "Settings", "settings",
]