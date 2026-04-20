"""
Retry: 异步重试工具

提供指数退避重试机制，适用于浏览器操作和网络请求的容错处理。

使用方式::

    from metagpt_browser.utils.retry import async_retry, with_timeout

    @async_retry(max_attempts=3, delay=2.0, exceptions=(TimeoutError, ConnectionError))
    async def flaky_operation():
        ...

    # 带超时的任务
    result = await with_timeout(some_coroutine(), timeout=30.0)
"""

from __future__ import annotations

import asyncio
import functools
import logging
import time
from typing import Any, Callable, Optional, Type, Tuple

logger = logging.getLogger(__name__)


def async_retry(
    max_attempts: int = 3,
    delay: float = 2.0,
    backoff: float = 2.0,
    max_delay: float = 60.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    on_retry: Optional[Callable] = None,
):
    """
    异步重试装饰器（指数退避）

    Args:
        max_attempts: 最大尝试次数（含首次）
        delay: 首次重试等待秒数
        backoff: 退避系数（每次重试延迟翻倍）
        max_delay: 最大等待秒数
        exceptions: 需要重试的异常类型元组
        on_retry: 每次重试前的回调函数（可选），接收 (attempt, exception) 参数

    Example::

        @async_retry(max_attempts=3, delay=1.0, exceptions=(TimeoutError,))
        async def navigate_page(url: str) -> str:
            ...
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            current_delay = delay
            last_exception: Optional[Exception] = None

            for attempt in range(1, max_attempts + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt == max_attempts:
                        logger.error(
                            f"[retry] {func.__name__} 达到最大重试次数 {max_attempts}，"
                            f"最后错误: {type(e).__name__}: {e}"
                        )
                        raise

                    logger.warning(
                        f"[retry] {func.__name__} 第 {attempt}/{max_attempts} 次失败: "
                        f"{type(e).__name__}: {e}。"
                        f"{current_delay:.1f}s 后重试..."
                    )

                    if on_retry:
                        try:
                            await on_retry(attempt, e) if asyncio.iscoroutinefunction(on_retry) else on_retry(attempt, e)
                        except Exception:
                            pass

                    await asyncio.sleep(current_delay)
                    current_delay = min(current_delay * backoff, max_delay)

            # 永远不应到达这里，但防止类型检查报警
            if last_exception:
                raise last_exception

        return wrapper
    return decorator


async def with_timeout(
    coro,
    timeout: float,
    timeout_message: str = "操作超时",
) -> Any:
    """
    为协程添加超时控制

    Args:
        coro: 要执行的协程
        timeout: 超时秒数
        timeout_message: 超时异常消息

    Returns:
        协程的返回值

    Raises:
        asyncio.TimeoutError: 超时时抛出

    Example::

        result = await with_timeout(navigate_page(url), timeout=30.0)
    """
    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except asyncio.TimeoutError:
        raise asyncio.TimeoutError(f"{timeout_message}（{timeout}s）")


class RateLimiter:
    """
    简单速率限制器（最小间隔控制）

    用于控制浏览器操作的请求频率，防止对目标网站造成压力。

    Example::

        limiter = RateLimiter(min_interval=1.0)
        await limiter.wait()  # 确保距上次操作至少 1 秒
        await navigate_page(url)
    """

    def __init__(self, min_interval: float = 1.0):
        self.min_interval = min_interval
        self._last_time: float = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        """等待到满足最小间隔后继续"""
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_time
            if elapsed < self.min_interval:
                await asyncio.sleep(self.min_interval - elapsed)
            self._last_time = time.monotonic()

    def reset(self) -> None:
        """重置计时器"""
        self._last_time = 0.0
