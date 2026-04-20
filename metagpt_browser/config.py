"""
Config: 统一配置管理（支持 Groq/DeepSeek/OpenAI 等多免费/付费 LLM）

支持来源（优先级从高到低）：
1. 代码直接传参
2. 环境变量
3. .env 文件
4. 默认值（Groq 免费 LLM）

使用方式::

    from metagpt_browser.config import Settings, LLMConfig

    # 方式一：全局单例（推荐）
    cfg = Settings.load()
    print(cfg.llm.model)        # "llama-3.3-70b-versatile"
    print(cfg.llm.provider)     # "groq"

    # 方式二：独立使用
    llm_cfg = LLMConfig.from_env()
    print(llm_cfg.get_llm_instance())  # 返回 langchain-compatible LLM

Groq 免费模型（无需信用卡）::

    - llama-3.3-70b-versatile   # 推荐：70B 大模型，速度快
    - llama-3.1-8b-instant      # 极快，适合简单任务
    - mixtral-8x7b-32768        # 稀疏专家模型

获取 API Key: https://console.groq.com/keys（免费，无需信用卡）
"""

from __future__ import annotations

import os
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# ─── 环境变量读取 ──────────────────────────────────────────────


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def _env_bool(key: str, default: bool = True) -> bool:
    val = os.environ.get(key, "")
    if val.lower() in ("false", "0", "no", "off"):
        return False
    if val.lower() in ("true", "1", "yes", "on"):
        return True
    return default


def _env_int(key: str, default: int = 0) -> int:
    try:
        return int(os.environ.get(key, str(default)))
    except ValueError:
        return default


def _env_float(key: str, default: float = 0.0) -> float:
    try:
        return float(os.environ.get(key, str(default)))
    except ValueError:
        return default


# ─── LLM 配置 ──────────────────────────────────────────────────

# Groq 免费模型（推荐）
GROQ_FREE_MODELS = [
    "llama-3.3-70b-versatile",  # 推荐：70B，速度快，免费额度充足
    "llama-3.1-8b-instant",      # 极快，适合简单任务
    "mixtral-8x7b-32768",         # 稀疏专家模型
    "llama-3.2-11b-vision-preview",  # 支持视觉
    "llama-3.2-1b-preview",       # 最小模型，极快
]

# DeepSeek 付费模型
DEEPSEEK_MODELS = ["deepseek-chat", "deepseek-coder"]


@dataclass
class LLMConfig:
    """
    LLM 配置（支持 Groq/DeepSeek/OpenAI 等多种 Provider）

    优先级：Groq 免费 > DeepSeek > OpenAI
    - Groq: 完全免费，速度快（推荐）
    - DeepSeek: 便宜，性能好
    - OpenAI: 付费，质量高
    """

    # Provider 选择
    provider: str = "groq"  # groq | deepseek | openai | anthropic | ollama

    # 模型
    model: str = "llama-3.3-70b-versatile"

    # 认证
    api_key: Optional[str] = None
    base_url: Optional[str] = None  # 自定义 API 端点

    # 生成参数
    temperature: float = 0.0
    max_tokens: int = 8192

    @classmethod
    def from_env(cls) -> "LLMConfig":
        """
        从环境变量加载配置。

        环境变量优先级：
        - LLM_PROVIDER      → provider
        - LLM_MODEL         → model
        - LLM_API_KEY       → api_key（优先级最高）
        - GROQ_API_KEY      → api_key（Groq 专用）
        - DEEPSEEK_API_KEY  → api_key（DeepSeek 专用）
        - OPENAI_API_KEY    → api_key（OpenAI 专用）
        - LLM_BASE_URL      → base_url
        """
        provider = _env("LLM_PROVIDER", "groq").lower()

        # API Key 优先级
        api_key = (
            _env("LLM_API_KEY")
            or _env("GROQ_API_KEY")
            or _env("DEEPSEEK_API_KEY")
            or _env("OPENAI_API_KEY")
            or None
        )

        # 模型默认值（根据 provider）
        default_model = {
            "groq": "llama-3.3-70b-versatile",
            "deepseek": "deepseek-chat",
            "openai": "gpt-4o",
            "anthropic": "claude-3-5-sonnet-20241022",
            "ollama": "llama3.1",
        }.get(provider, "llama-3.3-70b-versatile")

        model = _env("LLM_MODEL", default_model)

        # base_url
        base_url = _env("LLM_BASE_URL") or None

        # DeepSeek 特殊处理
        if provider == "deepseek" and not base_url:
            base_url = "https://api.deepseek.com"

        return cls(
            provider=provider,
            model=model,
            api_key=api_key if api_key else None,
            base_url=base_url,
            temperature=_env_float("LLM_TEMPERATURE", 0.0),
            max_tokens=_env_int("LLM_MAX_TOKENS", 8192),
        )

    def get_llm_instance(self) -> Any:
        """
        构建并返回 langchain-compatible LLM 实例。

        自动根据 provider 选择合适的 langchain adapter。
        返回的 LLM 可直接传给 browser-use Agent。

        Raises:
            ImportError: 缺少必要的 langchain 包
            ValueError: 配置不完整（如缺少 API Key）
        """
        if not self.api_key:
            raise ValueError(
                f"[LLMConfig] {self.provider} 需要 API Key。"
                f"请设置 GROQ_API_KEY / DEEPSEEK_API_KEY / OPENAI_API_KEY 环境变量。"
                f"\nGroq 免费获取: https://console.groq.com/keys"
            )

        if self.provider == "groq":
            return self._build_groq_llm()
        elif self.provider == "deepseek":
            return self._build_deepseek_llm()
        elif self.provider == "openai":
            return self._build_openai_llm()
        elif self.provider == "anthropic":
            return self._build_anthropic_llm()
        elif self.provider == "ollama":
            return self._build_ollama_llm()
        else:
            raise ValueError(f"[LLMConfig] 不支持的 provider: {self.provider}")

    def _build_groq_llm(self) -> Any:
        """构建 Groq LLM（免费额度，推荐）"""
        try:
            from langchain_groq import ChatGroq  # type: ignore
        except ImportError:
            raise ImportError(
                "请安装 langchain-groq: pip install langchain-groq"
            )

        return ChatGroq(
            model=self.model,
            api_key=self.api_key,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )

    def _build_deepseek_llm(self) -> Any:
        """构建 DeepSeek LLM（付费，便宜）"""
        try:
            from langchain_openai import ChatOpenAI  # type: ignore
        except ImportError:
            raise ImportError("请安装 langchain-openai: pip install langchain-openai")

        return ChatOpenAI(
            model=self.model,
            api_key=self.api_key,
            base_url=self.base_url or "https://api.deepseek.com",
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )

    def _build_openai_llm(self) -> Any:
        """构建 OpenAI LLM"""
        try:
            from langchain_openai import ChatOpenAI  # type: ignore
        except ImportError:
            raise ImportError("请安装 langchain-openai: pip install langchain-openai")

        kwargs: dict = {
            "model": self.model,
            "api_key": self.api_key,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if self.base_url:
            kwargs["base_url"] = self.base_url

        return ChatOpenAI(**kwargs)

    def _build_anthropic_llm(self) -> Any:
        """构建 Anthropic Claude LLM"""
        try:
            from langchain_anthropic import ChatAnthropic  # type: ignore
        except ImportError:
            raise ImportError("请安装 langchain-anthropic: pip install langchain-anthropic")

        return ChatAnthropic(
            model=self.model,
            api_key=self.api_key,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )

    def _build_ollama_llm(self) -> Any:
        """构建 Ollama 本地 LLM"""
        try:
            from langchain_ollama import ChatOllama  # type: ignore
        except ImportError:
            raise ImportError("请安装 langchain-ollama: pip install langchain-ollama")

        base_url = self.base_url or "http://localhost:11434"
        return ChatOllama(
            model=self.model,
            base_url=base_url,
            temperature=self.temperature,
        )

    def __repr__(self) -> str:
        key_info = "未设置" if not self.api_key else f"****{self.api_key[-4:]}"
        return (
            f"LLMConfig(provider={self.provider!r}, "
            f"model={self.model!r}, "
            f"api_key={key_info})"
        )


# ─── 浏览器配置 ────────────────────────────────────────────────


@dataclass
class BrowserConfig:
    """浏览器配置"""

    headless: bool = True
    max_sessions: int = 3
    session_timeout_seconds: int = 300
    navigation_timeout_ms: int = 30_000
    extra_args: list[str] = field(default_factory=list)
    user_agent: Optional[str] = None
    viewport_width: int = 1280
    viewport_height: int = 720

    @classmethod
    def from_env(cls) -> "BrowserConfig":
        extra_args_str = _env("BROWSER_EXTRA_ARGS", "")
        extra_args = [a.strip() for a in extra_args_str.split(",") if a.strip()]
        return cls(
            headless=_env_bool("BROWSER_HEADLESS", True),
            max_sessions=_env_int("BROWSER_MAX_SESSIONS", 3),
            session_timeout_seconds=_env_int("BROWSER_SESSION_TIMEOUT", 300),
            navigation_timeout_ms=_env_int("BROWSER_NAV_TIMEOUT_MS", 30_000),
            extra_args=extra_args,
            user_agent=_env("BROWSER_USER_AGENT") or None,
            viewport_width=_env_int("BROWSER_VIEWPORT_W", 1280),
            viewport_height=_env_int("BROWSER_VIEWPORT_H", 720),
        )


# ─── Agent 配置 ────────────────────────────────────────────────


@dataclass
class AgentConfig:
    """Agent 行为配置"""

    max_browser_steps: int = 20
    task_timeout_seconds: int = 300  # 增长默认超时（Groq 速度较慢）
    max_retries: int = 3
    retry_delay_seconds: float = 2.0
    rate_limit_seconds: float = 1.0

    @classmethod
    def from_env(cls) -> "AgentConfig":
        return cls(
            max_browser_steps=_env_int("AGENT_MAX_STEPS", 20),
            task_timeout_seconds=_env_int("AGENT_TASK_TIMEOUT", 300),
            max_retries=_env_int("AGENT_MAX_RETRIES", 3),
            retry_delay_seconds=_env_float("AGENT_RETRY_DELAY", 2.0),
            rate_limit_seconds=_env_float("AGENT_RATE_LIMIT", 1.0),
        )


# ─── 全局 Settings ─────────────────────────────────────────────


@dataclass
class Settings:
    """全局配置入口"""

    llm: LLMConfig = field(default_factory=LLMConfig)
    browser: BrowserConfig = field(default_factory=BrowserConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)
    log_level: str = "INFO"
    screenshots_dir: str = "./screenshots"

    _global_instance: Optional["Settings"] = field(default=None, init=False, repr=False)

    @classmethod
    def load(cls, env_file: Optional[str] = None) -> "Settings":
        """
        加载配置（自动读取 .env 文件）
        """
        _load_dotenv(env_file)
        return cls(
            llm=LLMConfig.from_env(),
            browser=BrowserConfig.from_env(),
            agent=AgentConfig.from_env(),
            log_level=_env("LOG_LEVEL", "INFO"),
            screenshots_dir=_env("SCREENSHOTS_DIR", "./screenshots"),
        )

    @classmethod
    def get_instance(cls) -> "Settings":
        """获取或创建全局单例配置"""
        if cls._global_instance is None:
            cls._global_instance = cls.load()
        return cls._global_instance

    @classmethod
    def reset(cls) -> None:
        """重置单例（测试用）"""
        cls._global_instance = None


def _load_dotenv(env_file: Optional[str] = None) -> None:
    """尝试加载 .env 文件"""
    try:
        from dotenv import load_dotenv  # type: ignore

        if env_file:
            load_dotenv(env_file, override=False)
            return

        search_paths = [
            Path.cwd() / ".env",
            Path.cwd().parent / ".env",
            Path(__file__).parent.parent / ".env",
        ]
        for p in search_paths:
            if p.exists():
                logger.info(f"加载 .env 配置: {p}")
                load_dotenv(p, override=False)
                return
    except ImportError:
        pass  # python-dotenv 未安装时忽略
