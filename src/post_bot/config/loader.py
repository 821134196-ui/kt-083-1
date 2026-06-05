"""配置加载器，支持 YAML 文件和环境变量覆盖."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from .models import AppConfig


class ConfigLoader:
    """配置加载器.

    加载优先级（低到高）:
    1. 默认值 (AppConfig 中定义)
    2. YAML 配置文件
    3. 环境变量 (POST_BOT_ 前缀)
    """

    DEFAULT_CONFIG_PATHS = [
        Path("./post_bot.yaml"),
        Path("./config/post_bot.yaml"),
        Path("~/.post_bot/config.yaml"),
    ]

    ENV_PREFIX = "POST_BOT_"

    def __init__(self, config_path: Optional[Path] = None) -> None:
        self.config_path = config_path or self._find_default_config()

    def _find_default_config(self) -> Optional[Path]:
        for path in self.DEFAULT_CONFIG_PATHS:
            expanded = path.expanduser()
            if expanded.exists():
                return expanded
        return None

    def load(self) -> AppConfig:
        """加载配置."""
        config_data: Dict[str, Any] = {}

        if self.config_path and self.config_path.exists():
            config_data = self._load_yaml(self.config_path)

        env_data = self._load_from_env()
        config_data = self._deep_merge(config_data, env_data)

        config = AppConfig.model_validate(config_data)
        config.ensure_directories()
        return config

    def _load_yaml(self, path: Path) -> Dict[str, Any]:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not isinstance(data, dict):
            return {}
        return data

    def _load_from_env(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        for key, value in os.environ.items():
            if not key.startswith(self.ENV_PREFIX):
                continue
            config_key = key[len(self.ENV_PREFIX):].lower().replace("__", ".")
            self._set_nested(result, config_key, self._parse_env_value(value))
        return result

    @staticmethod
    def _parse_env_value(value: str) -> Any:
        lower = value.strip().lower()
        if lower in ("true", "false"):
            return lower == "true"
        try:
            return int(value)
        except ValueError:
            pass
        try:
            return float(value)
        except ValueError:
            pass
        return value

    @staticmethod
    def _set_nested(data: Dict[str, Any], key_path: str, value: Any) -> None:
        keys = key_path.split(".")
        current = data
        for key in keys[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]
        current[keys[-1]] = value

    @staticmethod
    def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(base)
        for key, value in override.items():
            if (
                key in result
                and isinstance(result[key], dict)
                and isinstance(value, dict)
            ):
                result[key] = ConfigLoader._deep_merge(result[key], value)
            else:
                result[key] = value
        return result


_global_config: Optional[AppConfig] = None


def get_config(config_path: Optional[Path] = None) -> AppConfig:
    """获取全局配置（单例）."""
    global _global_config
    if _global_config is None:
        _global_config = ConfigLoader(config_path).load()
    return _global_config


def reload_config(config_path: Optional[Path] = None) -> AppConfig:
    """重新加载配置."""
    global _global_config
    _global_config = ConfigLoader(config_path).load()
    return _global_config
