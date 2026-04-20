"""
BrowserContextManager: 统一管理 browser-use 浏览器生命周期

职责：
- 浏览器进程启动/关闭
- BrowserSession 池化管理（多角色并发复用）
- 异步上下文管理器协议
- 异常安全（确保浏览器资源释放）
- 会话健康检查（自动替换失效会话）
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class BrowserSessionEntry:
    """池中的一个浏览器会话条目"""

    session: object  # browser_use.BrowserSession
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


class BrowserContextManager:
    """
    浏览器上下文管理器 —— 连接 MetaGPT 与 browser-use 的生命周期桥梁

    使用方式::

        async with BrowserContextManager() as mgr:
            session = await mgr.acquire()
            # ... 使用 session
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
        browser_args: Optional[list[str]] = None,
        session_max_age_seconds: int = 3600,
        acquire_timeout_seconds: float = 30.0,
    ):
        self.max_sessions = max_sessions
        self.headless = headless
        self.browser_args = browser_args or []
        self.session_max_age_seconds = session_max_age_seconds
        self.acquire_timeout_seconds = acquire_timeout_seconds

        self._sessions: list[BrowserSessionEntry] = []
        self._lock = asyncio.Lock()
        self._started = False
        self._shutdown_event = asyncio.Event()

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
        self._started = True
        self._shutdown_event.clear()
        logger.info(
            f"BrowserContextManager 启动 "
            f"(max_sessions={self.max_sessions}, headless={self.headless})"
        )

    async def stop(self) -> None:
        """关闭所有浏览器会话，释放资源"""
        if not self._started:
            return

        async with self._lock:
            logger.info(f"关闭所有浏览器会话（共 {len(self._sessions)} 个）...")
            close_tasks = []
            for entry in self._sessions:
                if hasattr(entry.session, "close"):
                    close_tasks.append(self._safe_close_session(entry.session))

            if close_tasks:
                await asyncio.gather(*close_tasks, return_exceptions=True)

            self._sessions.clear()
            self._started = False
            self._shutdown_event.set()
            logger.info("所有浏览器会话已关闭")

    async def _safe_close_session(self, session: object) -> None:
        """安全关闭单个会话（忽略关闭错误）"""
        try:
            await session.close()  # type: ignore[attr-defined]
        except Exception as e:
            logger.debug(f"关闭浏览器会话异常（已忽略）: {e}")

    # ─────────────────────────────────────────
    # 会话池管理
    # ─────────────────────────────────────────

    async def acquire(self, task_id: Optional[str] = None) -> object:
        """
        从池中获取一个空闲会话，若无空闲则创建新会话（最多 max_sessions 个）

        当池满时，轮询等待，直到 acquire_timeout_seconds 超时。

        Returns:
            browser_use.BrowserSession 实例

        Raises:
            asyncio.TimeoutError: 等待超时
            RuntimeError: 管理器未启动
        """
        if not self._started:
            await self.start()

        deadline = time.monotonic() + self.acquire_timeout_seconds

        while True:
            async with self._lock:
                # 1. 优先复用空闲会话（同时清理过期会话）
                for entry in self._sessions:
                    if not entry.in_use:
                        if self._is_session_healthy(entry):
                            entry.mark_used(task_id)
                            logger.debug(f"复用浏览器会话 (task={task_id}, use_count={entry.use_count})")
                            return entry.session
                        else:
                            # 异步替换失效会话
                            asyncio.create_task(self._replace_stale_session(entry))

                # 2. 创建新会话
                if len(self._sessions) < self.max_sessions:
                    session = await self._create_session()
                    entry = BrowserSessionEntry(session=session)
                    entry.mark_used(task_id)
                    self._sessions.append(entry)
                    logger.info(f"新建浏览器会话 #{len(self._sessions)} (task={task_id})")
                    return session

            # 3. 池满，等待
            if time.monotonic() > deadline:
                raise asyncio.TimeoutError(
                    f"等待浏览器会话超时 ({self.acquire_timeout_seconds}s)，"
                    f"池已满 (max_sessions={self.max_sessions})"
                )

            logger.debug("浏览器会话池已满，等待 0.5s...")
            await asyncio.sleep(0.5)

    async def release(self, session: object) -> None:
        """归还会话到池中"""
        async with self._lock:
            for entry in self._sessions:
                if entry.session is session:
                    entry.mark_released()
                    logger.debug(f"浏览器会话已归还（共使用 {entry.use_count} 次）")
                    return
            logger.warning("尝试归还不属于此管理器的会话")

    def _is_session_healthy(self, entry: BrowserSessionEntry) -> bool:
        """检查会话是否仍然健康（未超时）"""
        if entry.age_seconds() > self.session_max_age_seconds:
            logger.debug(f"会话已超龄 ({entry.age_seconds():.0f}s > {self.session_max_age_seconds}s)，标记为需替换")
            return False
        return True

    async def _replace_stale_session(self, old_entry: BrowserSessionEntry) -> None:
        """替换过期会话（后台任务）"""
        try:
            await self._safe_close_session(old_entry.session)
            new_session = await self._create_session()
            async with self._lock:
                # 找到 old_entry 并替换
                for i, e in enumerate(self._sessions):
                    if e is old_entry:
                        new_entry = BrowserSessionEntry(session=new_session)
                        self._sessions[i] = new_entry
                        logger.info("已替换过期浏览器会话")
                        return
        except Exception as e:
            logger.warning(f"替换过期会话失败: {e}")

    async def _create_session(self) -> object:
        """
        创建一个新的 browser-use BrowserSession

        兼容 browser-use >= 0.2.0 的 API
        """
        try:
            from browser_use import BrowserProfile, BrowserSession  # type: ignore

            profile = BrowserProfile(
                headless=self.headless,
                args=self.browser_args,
            )
            session = BrowserSession(browser_profile=profile)
            await session.start()
            return session
        except ImportError as e:
            raise ImportError(
                "未找到 browser-use，请执行: pip install browser-use playwright && playwright install chromium"
            ) from e

    # ─────────────────────────────────────────
    # 统计信息
    # ─────────────────────────────────────────

    def stats(self) -> dict:
        """返回当前池状态统计"""
        return {
            "started": self._started,
            "total_sessions": len(self._sessions),
            "in_use": sum(1 for e in self._sessions if e.in_use),
            "idle": sum(1 for e in self._sessions if not e.in_use),
            "max_sessions": self.max_sessions,
        }

    # ─────────────────────────────────────────
    # 上下文管理器
    # ─────────────────────────────────────────

    @asynccontextmanager
    async def session_context(self, task_id: Optional[str] = None):
        """上下文管理器：自动 acquire / release 会话"""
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
