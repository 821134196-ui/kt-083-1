"""退避策略 - 指数退避 + 抖动 + 平台限频."""
from __future__ import annotations

import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from ..config import get_config
from ..config.models import RetryConfig


@dataclass
class BackoffResult:
    """退避计算结果."""
    delay_seconds: float
    next_retry_at: datetime
    should_retry: bool
    reason: str = ""


class BackoffStrategy:
    """指数退避 + 抖动策略.

    退避公式:
        delay = min(initial_delay * (multiplier ^ attempt), max_delay)
        if jitter: delay *= random(0.5, 1.5)
    """

    def __init__(self, config: Optional[RetryConfig] = None) -> None:
        self._config = config or get_config().retry

    def calculate(
        self,
        attempt: int,
        error_code: Optional[str] = None,
        retry_after_hint: Optional[int] = None,
    ) -> BackoffResult:
        """计算下一次重试的等待时间.

        Args:
            attempt: 当前尝试次数（从 0 开始计数）
            error_code: 错误码，用于特殊处理（如 RATE_LIMITED）
            retry_after_hint: 服务器建议的重试等待秒数

        Returns:
            BackoffResult
        """
        if attempt >= self._config.max_attempts - 1:
            return BackoffResult(
                delay_seconds=0,
                next_retry_at=datetime.now(),
                should_retry=False,
                reason=f"已达到最大重试次数 {self._config.max_attempts}",
            )

        if retry_after_hint and retry_after_hint > 0:
            delay = float(retry_after_hint)
            reason = f"按服务器提示等待 {delay}s"
        elif error_code == "RATE_LIMITED":
            delay = min(
                self._config.initial_delay_seconds
                * (self._config.backoff_multiplier**attempt),
                self._config.max_delay_seconds,
            )
            delay = max(delay, 30.0)
            reason = f"限频退避: attempt={attempt}"
        else:
            delay = min(
                self._config.initial_delay_seconds
                * (self._config.backoff_multiplier**attempt),
                self._config.max_delay_seconds,
            )
            reason = f"指数退避: attempt={attempt}"

        if self._config.jitter:
            delay = delay * random.uniform(0.7, 1.3)

        next_retry_at = datetime.now() + timedelta(seconds=delay)

        return BackoffResult(
            delay_seconds=delay,
            next_retry_at=next_retry_at,
            should_retry=True,
            reason=reason,
        )

    def wait(self, delay_seconds: float) -> None:
        """阻塞等待指定秒数."""
        if delay_seconds > 0:
            time.sleep(delay_seconds)


class RateLimiter:
    """平台限频器 - 令牌桶算法."""

    def __init__(self, platform: str, rate_limit_per_hour: int) -> None:
        self.platform = platform
        self.rate_limit_per_hour = rate_limit_per_hour
        self._tokens: float = float(rate_limit_per_hour)
        self._last_refill = time.time()
        self._refill_rate = rate_limit_per_hour / 3600.0

    def _refill(self) -> None:
        now = time.time()
        elapsed = now - self._last_refill
        self._tokens = min(
            self.rate_limit_per_hour,
            self._tokens + elapsed * self._refill_rate,
        )
        self._last_refill = now

    @property
    def available_tokens(self) -> float:
        self._refill()
        return self._tokens

    def can_acquire(self, tokens: float = 1.0) -> bool:
        self._refill()
        return self._tokens >= tokens

    def acquire(self, tokens: float = 1.0, blocking: bool = True) -> bool:
        """获取令牌.

        Args:
            tokens: 需要的令牌数
            blocking: 是否阻塞等待

        Returns:
            是否成功获取
        """
        while True:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            if not blocking:
                return False
            needed = tokens - self._tokens
            wait_time = needed / self._refill_rate
            time.sleep(min(wait_time, 1.0))

    def estimated_wait_seconds(self, tokens: float = 1.0) -> float:
        """估算等待时间（秒）."""
        self._refill()
        if self._tokens >= tokens:
            return 0.0
        needed = tokens - self._tokens
        return needed / self._refill_rate


class RateLimiterRegistry:
    """限频器注册中心."""

    def __init__(self) -> None:
        self._limiters: dict[str, RateLimiter] = {}

    def get(self, platform: str, rate_limit_per_hour: Optional[int] = None) -> RateLimiter:
        """获取平台限频器."""
        if platform not in self._limiters:
            if rate_limit_per_hour is None:
                from ..config import get_config
                cfg = get_config()
                pf_cfg = cfg.platforms.get(platform)
                rate_limit_per_hour = pf_cfg.rate_limit_per_hour if pf_cfg else 30
            self._limiters[platform] = RateLimiter(platform, rate_limit_per_hour)
        return self._limiters[platform]


_global_rate_limiter_registry = RateLimiterRegistry()


def get_rate_limiter(platform: str) -> RateLimiter:
    """获取平台限频器."""
    return _global_rate_limiter_registry.get(platform)
