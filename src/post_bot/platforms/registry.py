"""平台适配器注册中心 - 可插拔注册机制."""
from __future__ import annotations

from typing import Dict, List, Optional, Type

from .base import BasePlatformAdapter
from .models import PlatformInfo


class PlatformRegistry:
    """平台适配器注册中心.

    使用方法:
        registry = PlatformRegistry()

        @registry.register("weibo")
        class WeiboAdapter(BasePlatformAdapter):
            ...

        adapter = registry.get("weibo")
    """

    def __init__(self) -> None:
        self._adapters: Dict[str, Type[BasePlatformAdapter]] = {}
        self._instances: Dict[str, BasePlatformAdapter] = {}

    def register(
        self, name: str
    ):
        """装饰器：注册一个平台适配器.

        Args:
            name: 平台唯一标识，如 "weibo", "xhs", "x"

        Returns:
            装饰器函数
        """

        def decorator(cls: Type[BasePlatformAdapter]) -> Type[BasePlatformAdapter]:
            if not issubclass(cls, BasePlatformAdapter):
                raise TypeError(
                    f"{cls.__name__} 必须继承自 BasePlatformAdapter"
                )
            if name in self._adapters:
                raise ValueError(f"平台 '{name}' 已被注册")
            self._adapters[name] = cls
            return cls

        return decorator

    def unregister(self, name: str) -> None:
        """注销一个平台适配器."""
        self._adapters.pop(name, None)
        self._instances.pop(name, None)

    def get(self, name: str) -> Optional[BasePlatformAdapter]:
        """获取平台适配器实例（懒加载单例）."""
        if name not in self._adapters:
            return None
        if name not in self._instances:
            self._instances[name] = self._adapters[name]()
        return self._instances[name]

    def get_or_raise(self, name: str) -> BasePlatformAdapter:
        """获取平台适配器实例，不存在则抛出异常."""
        adapter = self.get(name)
        if adapter is None:
            raise KeyError(f"平台 '{name}' 未注册")
        return adapter

    def has(self, name: str) -> bool:
        """检查平台是否已注册."""
        return name in self._adapters

    def list_platforms(self) -> List[str]:
        """列出所有已注册的平台名称."""
        return list(self._adapters.keys())

    def list_platform_info(self) -> List[PlatformInfo]:
        """列出所有已注册平台的元信息."""
        result = []
        for name in self._adapters:
            adapter = self.get(name)
            if adapter:
                result.append(adapter.get_platform_info())
        return result

    def get_enabled_platforms(
        self, enabled_platforms: Optional[List[str]] = None
    ) -> Dict[str, BasePlatformAdapter]:
        """获取指定的已启用平台适配器.

        Args:
            enabled_platforms: 要获取的平台列表，None 表示全部已注册的

        Returns:
            Dict[str, BasePlatformAdapter]: 平台名 -> 适配器实例
        """
        if enabled_platforms is None:
            names = self.list_platforms()
        else:
            names = [n for n in enabled_platforms if self.has(n)]
        return {n: self.get_or_raise(n) for n in names}


_global_registry = PlatformRegistry()


def get_global_registry() -> PlatformRegistry:
    """获取全局注册中心（单例）."""
    return _global_registry


def register_adapter(name: str):
    """模块级装饰器：注册到全局注册中心."""
    return get_global_registry().register(name)
