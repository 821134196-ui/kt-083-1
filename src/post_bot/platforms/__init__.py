"""平台适配器模块.

导入此模块时会自动注册所有内置的平台适配器。
"""
from .base import BasePlatformAdapter
from .models import AnalyticsData, PlatformContent, PlatformInfo, PublishResult
from .registry import (
    PlatformRegistry,
    get_global_registry,
    register_adapter,
)

from .impl import weibo, wechat, xiaohongshu, x_platform  # noqa: F401

__all__ = [
    "BasePlatformAdapter",
    "AnalyticsData",
    "PlatformContent",
    "PlatformInfo",
    "PublishResult",
    "PlatformRegistry",
    "get_global_registry",
    "register_adapter",
]
