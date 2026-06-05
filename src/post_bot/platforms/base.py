"""
平台适配器接口定义.

这是所有平台适配器必须实现的抽象基类。
新增平台的接入契约：
1. 继承 BasePlatformAdapter
2. 实现所有抽象方法
3. 通过 @register_adapter 装饰器注册
4. 在 platform_info 中声明平台能力
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from ..content.dto import PlatformAdaptation
from .models import AnalyticsData, PlatformContent, PlatformInfo, PublishResult


class BasePlatformAdapter(ABC):
    """平台适配器抽象基类.

    所有平台适配器必须继承此类并实现以下方法：
    - get_platform_info: 返回平台元信息
    - adapt_content: 将通用内容适配为平台特定格式
    - validate_content: 校验适配后的内容是否符合平台规则
    - publish: 执行发布操作
    - fetch_analytics: 获取发布后的数据统计（可选）
    - refresh_token: 刷新访问令牌（可选）
    """

    @abstractmethod
    def get_platform_info(self) -> PlatformInfo:
        """获取平台元信息.

        Returns:
            PlatformInfo: 平台名称、长度限制、支持的媒体类型等
        """
        ...

    @abstractmethod
    def adapt_content(
        self,
        title: str,
        content: str,
        summary: Optional[str] = None,
        tags: Optional[list] = None,
        media_files: Optional[list] = None,
        platform_specific: Optional[Dict[str, Any]] = None,
    ) -> PlatformContent:
        """将通用内容适配为平台特定格式.

        此方法负责:
        - 字数截断/调整
        - 标签转 hashtags
        - 媒体格式转换提示
        - 平台特定字段填充

        Args:
            title: 通用标题
            content: 通用正文
            summary: 通用摘要
            tags: 通用标签
            media_files: 媒体文件路径列表
            platform_specific: 平台特定的预配置内容

        Returns:
            PlatformContent: 适配后的平台内容
        """
        ...

    @abstractmethod
    def validate_content(self, adapted_content: PlatformContent) -> tuple[bool, list[str]]:
        """校验适配后的内容是否符合平台规则.

        Args:
            adapted_content: 适配后的平台内容

        Returns:
            tuple[bool, list[str]]: (是否合法, 错误信息列表)
        """
        ...

    @abstractmethod
    def publish(
        self,
        adapted_content: PlatformContent,
        token: str,
        account_id: Optional[str] = None,
    ) -> PublishResult:
        """执行发布操作.

        Args:
            adapted_content: 适配后的平台内容
            token: 访问令牌
            account_id: 账号 ID（可选）

        Returns:
            PublishResult: 发布结果
        """
        ...

    def fetch_analytics(
        self,
        platform_content_id: str,
        token: str,
        account_id: Optional[str] = None,
    ) -> Optional[AnalyticsData]:
        """获取发布后的数据统计（可选实现）.

        Args:
            platform_content_id: 平台返回的内容 ID
            token: 访问令牌
            account_id: 账号 ID

        Returns:
            Optional[AnalyticsData]: 统计数据，若不支持则返回 None
        """
        return None

    def refresh_token(self, refresh_token: str) -> Optional[Dict[str, Any]]:
        """刷新访问令牌（可选实现）.

        Args:
            refresh_token: 刷新令牌

        Returns:
            Optional[Dict[str, Any]]:
                包含 access_token, refresh_token, expires_at 等信息的字典
                若不支持刷新则返回 None
        """
        return None

    def is_token_valid(self, token_data: Dict[str, Any]) -> bool:
        """检查令牌是否有效（可选重写）.

        默认检查 expires_at 字段.

        Args:
            token_data: 令牌信息字典

        Returns:
            bool: 令牌是否有效
        """
        from datetime import datetime

        expires_at = token_data.get("expires_at")
        if expires_at is None:
            return True
        if isinstance(expires_at, str):
            try:
                expires_at = datetime.fromisoformat(expires_at)
            except (ValueError, TypeError):
                return True
        if isinstance(expires_at, datetime):
            return expires_at > datetime.now()
        return True
