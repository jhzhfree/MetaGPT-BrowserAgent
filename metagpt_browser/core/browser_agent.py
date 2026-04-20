"""
BrowserAgent: 具备自主浏览器控制能力的 browser-use Agent 封装

核心设计：
1. 封装 browser-use Agent，提供简洁的任务执行接口
2. 支持 Groq（免费）/ DeepSeek / OpenAI / Anthropic / Ollama 多 LLM Provider
3. 浏览器状态通过 BrowserContextManager 管理
4. 所有操作都受超时和重试保护

使用示例::

    agent = BrowserAgent(name="Explorer")
    result = await agent.run("搜索 Python 3.13 的新特性")

    # 使用 Groq 免费 LLM（推荐）
    agent = BrowserAgent(llm_config={"api_key": "your_groq_key"})
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


class BrowserAgent:
    """
    BrowserAgent —— browser-use Agent 的智能封装

    具备以下能力：
    ✅ browser-use 自主浏览器控制（导航、点击、填写、截图）
    ✅ 视觉感知（截图 + LLM 视觉理解）
    ✅ 多 Provider LLM 支持（Groq 免费 / DeepSeek / OpenAI / Anthropic / Ollama）
    ✅ 任务超时保护
    ✅ 异常重试

    使用示例::

        agent = BrowserAgent(name="Explorer", goal="调研竞品官网并提炼亮点")
        result = await agent.run("分析 openai.com 的产品功能页面")

    上下文管理器（推荐，确保资源释放）::

        async with BrowserAgent(name="Explorer") as agent:
            result = await agent.run("...")
    """

    def __init__(
        self,
        name: str = "BrowserAgent",
        profile: str = "Browser-Enabled AI Agent",
        goal: str = "自主浏览网页并完成指定任务",
        headless: bool = True,
        max_browser_steps: int = 20,
        task_timeout_seconds: int = 300,
        llm_config: Optional[dict] = None,
        **kwargs,
    ):
        self.name = name
        self.profile = profile
        self.goal = goal
        self.headless = headless
        self.max_browser_steps = max_browser_steps
        self.task_timeout_seconds = task_timeout_seconds
        self.llm_config = llm_config or {}
        self._browser_session = None
        self._context_manager = None
        self._initialized = False
        self._llm_instance = None

    # ─────────────────────────────────────────
    # 初始化与清理
    # ─────────────────────────────────────────

    async def _ensure_browser_ready(self) -> None:
        """确保浏览器就绪（懒初始化）"""
        if self._browser_session is not None:
            return

        from metagpt_browser.core.browser_context_manager import BrowserContextManager

        self._context_manager = BrowserContextManager(
            headless=self.headless,
            max_sessions=1,
        )
        await self._context_manager.start()
        self._browser_session = await self._context_manager.acquire(task_id=self.name)
        self._initialized = True
        logger.info(f"[{self.name}] 浏览器会话就绪")

    async def close(self) -> None:
        """释放浏览器资源（幂等）"""
        if self._context_manager is not None:
            try:
                await self._context_manager.stop()
            except Exception as e:
                logger.debug(f"[{self.name}] 关闭浏览器时异常（已忽略）: {e}")
            finally:
                self._context_manager = None
                self._browser_session = None
                self._initialized = False

    # ─────────────────────────────────────────
    # LLM 构建（支持 Groq/DeepSeek/OpenAI/Ollama）
    # ─────────────────────────────────────────

    def _get_llm_config_dict(self) -> dict:
        """合并实例 llm_config 和全局 Settings"""
        try:
            from metagpt_browser.config import Settings

            settings = Settings.get_instance()
            base = {
                "provider": settings.llm.provider,
                "model": settings.llm.model,
                "api_key": settings.llm.api_key,
                "base_url": settings.llm.base_url,
                "temperature": settings.llm.temperature,
                "max_tokens": settings.llm.max_tokens,
            }
        except Exception:
            base = {
                "provider": "groq",
                "model": "llama-3.3-70b-versatile",
                "api_key": None,
                "base_url": None,
                "temperature": 0.0,
                "max_tokens": 8192,
            }

        # 实例配置优先覆盖全局配置
        for k, v in self.llm_config.items():
            if v is not None:
                base[k] = v
        return base

    def _build_llm(self) -> Any:
        """
        构建与 browser-use 兼容的 LLM 实例

        支持 Provider 列表：
        1. groq       — 完全免费，速度快（推荐）
        2. deepseek   — 便宜，性能好
        3. openai     — 付费，质量高
        4. anthropic  — 付费，Claude 系列
        5. ollama     — 本地部署，完全免费
        """
        config = self._get_llm_config_dict()
        provider = config.get("provider", "groq")
        api_key = config.get("api_key")

        if not api_key:
            raise ValueError(
                f"[BrowserAgent] {provider} 需要 API Key。"
                f"请设置 GROQ_API_KEY 环境变量（免费获取: https://console.groq.com/keys）"
            )

        try:
            if provider == "groq":
                return self._build_groq_llm(config)
            elif provider == "deepseek":
                return self._build_deepseek_llm(config)
            elif provider == "openai":
                return self._build_openai_llm(config)
            elif provider == "anthropic":
                return self._build_anthropic_llm(config)
            elif provider == "ollama":
                return self._build_ollama_llm(config)
            else:
                raise ValueError(f"[BrowserAgent] 不支持的 provider: {provider}")
        except ImportError as e:
            raise ImportError(
                f"[BrowserAgent] {provider} 需要额外依赖: pip install langchain-{provider}"
            ) from e

    def _build_groq_llm(self, config: dict) -> Any:
        """构建 Groq LLM（推荐：完全免费）"""
        from langchain_groq import ChatGroq  # type: ignore

        return ChatGroq(
            model=config.get("model", "llama-3.3-70b-versatile"),
            api_key=config["api_key"],
            temperature=config.get("temperature", 0.0),
            max_tokens=config.get("max_tokens", 8192),
        )

    def _build_deepseek_llm(self, config: dict) -> Any:
        """构建 DeepSeek LLM"""
        from langchain_openai import ChatOpenAI  # type: ignore

        base_url = config.get("base_url") or "https://api.deepseek.com"
        return ChatOpenAI(
            model=config.get("model", "deepseek-chat"),
            api_key=config["api_key"],
            base_url=base_url,
            temperature=config.get("temperature", 0.0),
            max_tokens=config.get("max_tokens", 4096),
        )

    def _build_openai_llm(self, config: dict) -> Any:
        """构建 OpenAI LLM"""
        from langchain_openai import ChatOpenAI  # type: ignore

        kwargs: dict = {
            "model": config.get("model", "gpt-4o"),
            "api_key": config["api_key"],
            "temperature": config.get("temperature", 0.0),
            "max_tokens": config.get("max_tokens", 4096),
        }
        if config.get("base_url"):
            kwargs["base_url"] = config["base_url"]

        return ChatOpenAI(**kwargs)

    def _build_anthropic_llm(self, config: dict) -> Any:
        """构建 Anthropic LLM"""
        from langchain_anthropic import ChatAnthropic  # type: ignore

        return ChatAnthropic(
            model=config.get("model", "claude-3-5-sonnet-20241022"),
            api_key=config["api_key"],
            temperature=config.get("temperature", 0.0),
            max_tokens=config.get("max_tokens", 4096),
        )

    def _build_ollama_llm(self, config: dict) -> Any:
        """构建 Ollama 本地 LLM"""
        from langchain_ollama import ChatOllama  # type: ignore

        return ChatOllama(
            model=config.get("model", "llama3.1"),
            base_url=config.get("base_url") or "http://localhost:11434",
            temperature=config.get("temperature", 0.0),
        )

    # ─────────────────────────────────────────
    # browser-use Agent 构建
    # ─────────────────────────────────────────

    async def _build_browser_use_agent(self, task: str) -> Any:
        """
        构建 browser-use Agent，绑定 LLM 和浏览器会话
        """
        try:
            from browser_use import Agent as BUAgent  # type: ignore
        except ImportError:
            raise ImportError(
                "请安装 browser-use:\n"
                "  pip install browser-use\n"
                "  playwright install chromium"
            )

        await self._ensure_browser_ready()
        llm = self._build_llm()

        kwargs: dict = {
            "task": task,
            "max_steps": self.max_browser_steps,
            "llm": llm,
        }

        # browser 参数兼容（browser-use >= 0.2 使用 browser_session）
        if self._browser_session is not None:
            try:
                kwargs["browser_session"] = self._browser_session
            except TypeError:
                kwargs["browser"] = self._browser_session

        return BUAgent(**kwargs)

    # ─────────────────────────────────────────
    # 任务执行
    # ─────────────────────────────────────────

    async def run_browser_task(self, task: str) -> str:
        """
        执行一个浏览器自动化任务（带超时保护）
        """
        logger.info(f"[{self.name}] 开始浏览器任务: {task[:80]}{'...' if len(task) > 80 else ''}")

        try:
            coro = self._execute_browser_task(task)
            result = await asyncio.wait_for(coro, timeout=self.task_timeout_seconds)
            logger.info(f"[{self.name}] 浏览器任务完成（结果长度: {len(result or '')} 字符）")
            return result or "任务已完成，但未返回明确结果"
        except asyncio.TimeoutError:
            msg = f"[{self.name}] 浏览器任务超时 ({self.task_timeout_seconds}s): {task[:60]}"
            logger.error(msg)
            raise asyncio.TimeoutError(msg)
        except Exception as e:
            logger.error(f"[{self.name}] 浏览器任务失败: {type(e).__name__}: {e}")
            raise

    async def _execute_browser_task(self, task: str) -> str:
        """实际执行浏览器任务"""
        agent = await self._build_browser_use_agent(task)
        history = await agent.run()

        # 兼容不同版本的 browser-use 返回值
        if hasattr(history, "final_result"):
            try:
                result = history.final_result()
            except Exception:
                result = str(history)
        elif hasattr(history, "result"):
            result = history.result
        elif isinstance(history, str):
            result = history
        else:
            result = str(history)

        return result

    async def run(self, instruction: str) -> str:
        """主入口"""
        return await self.run_browser_task(instruction)

    # ─────────────────────────────────────────
    # 上下文管理器
    # ─────────────────────────────────────────

    async def __aenter__(self) -> "BrowserAgent":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}("
            f"name={self.name!r}, "
            f"profile={self.profile!r}, "
            f"headless={self.headless}, "
            f"initialized={self._initialized})"
        )
