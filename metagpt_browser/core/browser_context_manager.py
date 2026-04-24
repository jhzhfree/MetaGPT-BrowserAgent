"""
BrowserContextManager: 统一管理 Playwright 浏览器生命周期

职责：
- 浏览器进程启动/关闭（直接使用 Playwright，不依赖 browser-use BrowserSession）
- Page 池化管理（多角色并发复用）
- 异步上下文管理器协议
- 异常安全（确保浏览器资源释放）
- 会话健康检查（自动替换失效会话）

Note: browser-use 0.12.x 的 BrowserSession.start() 存在挂起问题，
      本实现直接使用 Playwright async API 避免该问题。
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Optional, Any

logger = logging.getLogger(__name__)


@dataclass
class PageEntry:
    """池中的一个 Playwright Page 条目"""

    page: Any  # playwright.async_api.Page
    in_use: bool = False
    task_id: Optional[str] = None
    created_at: float = field(default_factory=time.monotonic)
    last_used_at: float = field(default_factory=time.monotonic)
    use_count: int = 0

    def mark_used(self, task_id: Optional[str] = None) -> None:
        self.in_use = True
        self.task_id = task_id
        self.last_used_at = time.monotonic()
        self.use_count += 1

    def mark_released(self) -> None:
        self.in_use = False
        self.task_id = None

    def age_seconds(self) -> float:
        return time.monotonic() - self.created_at

    def idle_seconds(self) -> float:
        return time.monotonic() - self.last_used_at


class _PlaywrightPage:
    """
    轻量包装器，提供与 browser-use BrowserSession 兼容的 get_current_page() 接口。

    这样 browser_tool.py 里的 session.get_current_page() 调用可以无缝衔接。
    """

    def __init__(self, page: Any):
        self._page = page

    async def get_current_page(self) -> Any:
        """返回 Playwright Page 对象"""
        return self._page

    async def close(self) -> None:
        """关闭 Page"""
        try:
            if not self._page.is_closed():
                await self._page.close()
        except Exception:
            pass


class BrowserContextManager:
    """
    浏览器上下文管理器 —— 直接使用 Playwright 管理浏览器生命周期

    使用方式::

        async with BrowserContextManager() as mgr:
            session = await mgr.acquire()
            page = await session.get_current_page()
            await page.goto("https://example.com")
            await mgr.release(session)

    或直接作为单例使用::

        mgr = BrowserContextManager.get_instance()
        await mgr.start()

    注意：单例状态通过 reset_instance() 清除（主要用于测试）
    """

    _instance: Optional["BrowserContextManager"] = None
    _instance_lock: asyncio.Lock = asyncio.Lock()

    def __init__(
        self,
        max_sessions: int = 3,
        headless: bool = True,
        browser_args: Optional[list] = None,
        session_max_age_seconds: int = 3600,
        acquire_timeout_seconds: float = 30.0,
    ):
        self.max_sessions = max_sessions
        self.headless = headless
        self.browser_args = browser_args or []
        self.session_max_age_seconds = session_max_age_seconds
        self.acquire_timeout_seconds = acquire_timeout_seconds

        self._pages: list[PageEntry] = []
        self._lock = asyncio.Lock()
        self._started = False
        self._shutdown_event = asyncio.Event()

        # Playwright 内部对象
        self._playwright = None
        self._browser = None

    # ─────────────────────────────────────────
    # 单例管理
    # ─────────────────────────────────────────

    @classmethod
    def get_instance(cls, **kwargs) -> "BrowserContextManager":
        """获取全局单例（进程内共享浏览器资源）"""
        if cls._instance is None:
            cls._instance = cls(**kwargs)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """重置单例（测试用）"""
        cls._instance = None

    # ─────────────────────────────────────────
    # 生命周期
    # ─────────────────────────────────────────

    async def start(self) -> None:
        """启动浏览器管理器（幂等，重复调用安全）"""
        if self._started:
            return

        from playwright.async_api import async_playwright

        logger.info(
            f"BrowserContextManager 启动 "
            f"(max_sessions={self.max_sessions}, headless={self.headless})"
        )
        self._playwright = await async_playwright().start()
        launch_args = ["--no-sandbox", "--disable-dev-shm-usage"] + self.browser_args
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless,
            args=launch_args,
        )
        self._started = True
        self._shutdown_event.clear()
        logger.info("Playwright 浏览器已启动")

    async def stop(self) -> None:
        """关闭所有 Page，释放浏览器资源"""
        if not self._started:
            return

        async with self._lock:
            logger.info(f"关闭所有 Page（共 {len(self._pages)} 个）...")
            close_tasks = [entry.page.close() for entry in self._pages]
            if close_tasks:
                await asyncio.gather(*close_tasks, return_exceptions=True)
            self._pages.clear()

        if self._browser:
            try:
                await self._browser.close()
            except Exception as e:
                logger.debug(f"关闭浏览器异常（已忽略）: {e}")

        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception as e:
                logger.debug(f"停止 Playwright 异常（已忽略）: {e}")

        self._started = False
        self._shutdown_event.set()
        logger.info("浏览器资源已完全释放")

    # ─────────────────────────────────────────
    # 会话池管理
    # ─────────────────────────────────────────

    async def acquire(self, task_id: Optional[str] = None) -> _PlaywrightPage:
        """
        从池中获取一个空闲 Page 包装对象，若无空闲则创建新 Page（最多 max_sessions 个）

        Returns:
            _PlaywrightPage 实例，兼容 browser-use BrowserSession 接口

        Raises:
            asyncio.TimeoutError: 等待超时
            RuntimeError: 管理器未启动
        """
        if not self._started:
            await self.start()

        deadline = time.monotonic() + self.acquire_timeout_seconds

        while True:
            async with self._lock:
                # 1. 优先复用空闲 Page
                for entry in self._pages:
                    if not entry.in_use:
                        if self._is_page_healthy(entry):
                            entry.mark_used(task_id)
                            logger.debug(f"复用 Page (task={task_id}, use_count={entry.use_count})")
                            return _PlaywrightPage(entry.page)
                        else:
                            # 替换过期 Page
                            asyncio.create_task(self._replace_stale_page(entry))

                # 2. 创建新 Page
                if len(self._pages) < self.max_sessions:
                    page = await self._create_page()
                    entry = PageEntry(page=page)
                    entry.mark_used(task_id)
                    self._pages.append(entry)
                    logger.info(f"新建 Page #{len(self._pages)} (task={task_id})")
                    return _PlaywrightPage(page)

            # 3. 池满，等待
            if time.monotonic() > deadline:
                raise asyncio.TimeoutError(
                    f"等待浏览器 Page 超时 ({self.acquire_timeout_seconds}s)，"
                    f"池已满 (max_sessions={self.max_sessions})"
                )

            logger.debug("Page 池已满，等待 0.5s...")
            await asyncio.sleep(0.5)

    async def release(self, session: _PlaywrightPage) -> None:
        """归还 Page 到池中"""
        async with self._lock:
            for entry in self._pages:
                if entry.page is session._page:
                    entry.mark_released()
                    logger.debug(f"Page 已归还（共使用 {entry.use_count} 次）")
                    return
            logger.warning("尝试归还不属于此管理器的 Page")

    def _is_page_healthy(self, entry: PageEntry) -> bool:
        """检查 Page 是否仍然健康"""
        if entry.page.is_closed():
            logger.debug("Page 已关闭，标记为需替换")
            return False
        if entry.age_seconds() > self.session_max_age_seconds:
            logger.debug(f"Page 已超龄 ({entry.age_seconds():.0f}s)，标记为需替换")
            return False
        return True

    async def _replace_stale_page(self, old_entry: PageEntry) -> None:
        """替换过期 Page（后台任务）"""
        try:
            try:
                await old_entry.page.close()
            except Exception:
                pass
            new_page = await self._create_page()
            async with self._lock:
                for i, e in enumerate(self._pages):
                    if e is old_entry:
                        self._pages[i] = PageEntry(page=new_page)
                        logger.info("已替换过期 Page")
                        return
        except Exception as e:
            logger.warning(f"替换过期 Page 失败: {e}")

    async def _create_page(self) -> Any:
        """创建新的 Playwright Page"""
        context = await self._browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        page = await context.new_page()
        return page

    # ─────────────────────────────────────────
    # 统计信息
    # ─────────────────────────────────────────

    def stats(self) -> dict:
        """返回当前池状态统计"""
        return {
            "started": self._started,
            "total_pages": len(self._pages),
            "in_use": sum(1 for e in self._pages if e.in_use),
            "idle": sum(1 for e in self._pages if not e.in_use),
            "max_sessions": self.max_sessions,
        }

    # ─────────────────────────────────────────
    # 上下文管理器
    # ─────────────────────────────────────────

    @asynccontextmanager
    async def session_context(self, task_id: Optional[str] = None):
        """上下文管理器：自动 acquire / release"""
        session = await self.acquire(task_id=task_id)
        try:
            yield session
        finally:
            await self.release(session)

    async def __aenter__(self) -> "BrowserContextManager":
        await self.start()
        return self

    async def __aexit__(self, *args) -> None:
        await self.stop()


# 向后兼容：BrowserSessionEntry 别名
BrowserSessionEntry = PageEntry
