"""内容管理模块."""
from .dto import (
    ContentCreate,
    ContentOut,
    ContentUpdate,
    MaterialCreate,
    MaterialOut,
    PlatformAdaptation,
)
from .service import ContentService

__all__ = [
    "ContentService",
    "ContentCreate",
    "ContentOut",
    "ContentUpdate",
    "MaterialCreate",
    "MaterialOut",
    "PlatformAdaptation",
]
