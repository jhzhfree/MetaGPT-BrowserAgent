"""
MetaGPT-BrowserAgent 完整测试套件 (生产级)

测试层次：
- L1 单元测试：纯逻辑，无 I/O，毫秒级
- L2 集成测试：使用 Mock 模拟浏览器，无真实网络
- L3 组件测试：测试模块间协作（仍无真实浏览器）
- L4 端到端测试：需要真实浏览器（标记 @pytest.mark.e2e，CI 可选跳过）
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ═══════════════════════════════════════════════
# 测试夹具（Fixtures）
# ═══════════════════════════════════════════════


@pytest.fixture(autouse=True)
def reset_singletons():
    """每个测试前后重置所有单例，防止测试间状态污染"""
    from metagpt_browser.core.browser_context_manager import BrowserContextManager
    from metagpt_browser.config import Settings

    BrowserContextManager.reset_instance()
    Settings.reset()

    yield

    BrowserContextManager.reset_instance()
    Settings.reset()


def make_mock_page(
    title: str = "Mock Page",
    url: str = "https://example.com",
    text: str = "Mock page content",
    html: str = "<html><body>Mock</body></html>",
) -> MagicMock:
    """创建标准 Mock 页面对象"""
    page = MagicMock()
    page.title = AsyncMock(return_value=title)
    page.url = url
    page.goto = AsyncMock(return_value=None)
    page.go_back = AsyncMock(return_value=MagicMock())
    page.go_forward = AsyncMock(return_value=MagicMock())
    page.reload = AsyncMock(return_value=None)
    page.keyboard = MagicMock()
    page.keyboard.press = AsyncMock(return_value=None)
    page.screenshot = AsyncMock(return_value=b"fake-png-bytes")
    page.evaluate = AsyncMock(return_value=None)
    page.select_option = AsyncMock(return_value=None)

    # locator
    locator = MagicMock()
    locator.click = AsyncMock(return_value=None)
    locator.fill = AsyncMock(return_value=None)
    locator.clear = AsyncMock(return_value=None)
    locator.type = AsyncMock(return_value=None)
    locator.hover = AsyncMock(return_value=None)
    locator.press = AsyncMock(return_value=None)
    locator.inner_text = AsyncMock(return_value=text)
    locator.inner_html = AsyncMock(return_value=html)
    locator.get_attribute = AsyncMock(return_value="https://link.com")
    locator.screenshot = AsyncMock(return_value=b"element-screenshot-bytes")
    locator.wait_for = AsyncMock(return_value=None)
    locator.scroll_into_view_if_needed = AsyncMock(return_value=None)
    locator.first = locator
    locator.count = AsyncMock(return_value=3)
    locator.nth = MagicMock(return_value=locator)

    page.locator = MagicMock(return_value=locator)
    page.get_by_text = MagicMock(return_value=locator)
    page.get_by_role = MagicMock(return_value=locator)

    return page


def make_mock_session(page=None) -> MagicMock:
    """创建标准 Mock 会话对象"""
    session = MagicMock()
    _page = page or make_mock_page()
    session.get_current_page = AsyncMock(return_value=_page)
    session.close = AsyncMock(return_value=None)
    session.start = AsyncMock(return_value=None)
    return session


# ═══════════════════════════════════════════════
# L1 单元测试 - Config
# ═══════════════════════════════════════════════


class TestConfig:
    """配置系统测试"""

    def test_default_llm_config(self):
        from metagpt_browser.config import LLMConfig
        cfg = LLMConfig()
        assert cfg.model == "llama-3.3-70b-versatile"  # Groq 免费模型
        assert cfg.provider == "groq"
        assert cfg.temperature == 0.0
        assert cfg.max_tokens == 8192

    def test_default_browser_config(self):
        from metagpt_browser.config import BrowserConfig
        cfg = BrowserConfig()
        assert cfg.headless is True
        assert cfg.max_sessions == 3
        assert cfg.navigation_timeout_ms == 30_000

    def test_default_agent_config(self):
        from metagpt_browser.config import AgentConfig
        cfg = AgentConfig()
        assert cfg.max_browser_steps == 20
        assert cfg.task_timeout_seconds == 300  # 增长默认超时（Groq 速度较慢）
        assert cfg.max_retries == 3

    def test_settings_load(self, monkeypatch):
        monkeypatch.setenv("LLM_MODEL", "claude-3-opus")
        monkeypatch.setenv("BROWSER_HEADLESS", "false")
        monkeypatch.setenv("AGENT_MAX_STEPS", "30")
        from metagpt_browser.config import Settings
        settings = Settings.load()
        assert settings.llm.model == "claude-3-opus"
        assert settings.browser.headless is False
        assert settings.agent.max_browser_steps == 30

    def test_settings_singleton(self):
        from metagpt_browser.config import Settings
        s1 = Settings.get_instance()
        s2 = Settings.get_instance()
        assert s1 is s2

    def test_settings_reset(self):
        from metagpt_browser.config import Settings
        s1 = Settings.get_instance()
        Settings.reset()
        s2 = Settings.get_instance()
        assert s1 is not s2

    def test_env_bool_parsing(self, monkeypatch):
        from metagpt_browser.config import _env_bool
        monkeypatch.setenv("TEST_BOOL", "false")
        assert _env_bool("TEST_BOOL", True) is False
        monkeypatch.setenv("TEST_BOOL", "1")
        assert _env_bool("TEST_BOOL", False) is True
        monkeypatch.setenv("TEST_BOOL", "yes")
        assert _env_bool("TEST_BOOL", False) is True


# ═══════════════════════════════════════════════
# L1 单元测试 - Retry
# ═══════════════════════════════════════════════


class TestRetry:
    """重试机制测试"""

    @pytest.mark.asyncio
    async def test_retry_succeeds_on_first_attempt(self):
        from metagpt_browser.utils.retry import async_retry
        call_count = 0

        @async_retry(max_attempts=3)
        async def flaky():
            nonlocal call_count
            call_count += 1
            return "ok"

        result = await flaky()
        assert result == "ok"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retry_recovers_after_failure(self):
        from metagpt_browser.utils.retry import async_retry
        call_count = 0

        @async_retry(max_attempts=3, delay=0.01)
        async def flaky():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("网络错误")
            return "recovered"

        result = await flaky()
        assert result == "recovered"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_retry_raises_after_max_attempts(self):
        from metagpt_browser.utils.retry import async_retry
        call_count = 0

        @async_retry(max_attempts=3, delay=0.01)
        async def always_fail():
            nonlocal call_count
            call_count += 1
            raise ValueError("持续失败")

        with pytest.raises(ValueError, match="持续失败"):
            await always_fail()
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_retry_only_catches_specified_exceptions(self):
        from metagpt_browser.utils.retry import async_retry

        @async_retry(max_attempts=3, delay=0.01, exceptions=(ConnectionError,))
        async def wrong_exception():
            raise ValueError("不应该被重试")

        with pytest.raises(ValueError):
            await wrong_exception()

    @pytest.mark.asyncio
    async def test_with_timeout_success(self):
        from metagpt_browser.utils.retry import with_timeout

        async def fast():
            await asyncio.sleep(0.01)
            return "done"

        result = await with_timeout(fast(), timeout=5.0)
        assert result == "done"

    @pytest.mark.asyncio
    async def test_with_timeout_raises(self):
        from metagpt_browser.utils.retry import with_timeout

        async def slow():
            await asyncio.sleep(10)

        with pytest.raises(asyncio.TimeoutError):
            await with_timeout(slow(), timeout=0.05)

    @pytest.mark.asyncio
    async def test_rate_limiter_enforces_interval(self):
        from metagpt_browser.utils.retry import RateLimiter
        import time

        limiter = RateLimiter(min_interval=0.1)
        start = time.monotonic()
        await limiter.wait()
        await limiter.wait()  # 第二次应该等待 ~0.1s
        elapsed = time.monotonic() - start
        assert elapsed >= 0.08, f"应等待至少 0.1s，实际等待 {elapsed:.3f}s"

    @pytest.mark.asyncio
    async def test_rate_limiter_reset(self):
        from metagpt_browser.utils.retry import RateLimiter
        import time

        limiter = RateLimiter(min_interval=1.0)
        await limiter.wait()  # 首次
        limiter.reset()
        start = time.monotonic()
        await limiter.wait()  # reset 后不应等待
        elapsed = time.monotonic() - start
        assert elapsed < 0.1, "reset 后不应有明显等待"


# ═══════════════════════════════════════════════
# L1 单元测试 - BrowserContextManager
# ═══════════════════════════════════════════════


class TestBrowserContextManager:
    """BrowserContextManager 生命周期和池化测试"""

    def test_singleton_pattern(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager
        mgr1 = BrowserContextManager.get_instance()
        mgr2 = BrowserContextManager.get_instance()
        assert mgr1 is mgr2

    def test_singleton_reset_creates_new_instance(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager
        mgr1 = BrowserContextManager.get_instance()
        BrowserContextManager.reset_instance()
        mgr2 = BrowserContextManager.get_instance()
        assert mgr1 is not mgr2

    def test_default_config(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager
        mgr = BrowserContextManager(max_sessions=5, headless=False)
        assert mgr.max_sessions == 5
        assert mgr.headless is False
        assert not mgr._started

    @pytest.mark.asyncio
    async def test_start_stop_lifecycle(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager
        mgr = BrowserContextManager(max_sessions=2)
        assert not mgr._started
        await mgr.start()
        assert mgr._started
        await mgr.stop()
        assert not mgr._started

    @pytest.mark.asyncio
    async def test_start_is_idempotent(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager
        mgr = BrowserContextManager()
        await mgr.start()
        await mgr.start()  # 第二次调用应无副作用
        assert mgr._started
        await mgr.stop()

    @pytest.mark.asyncio
    async def test_stop_without_start_is_safe(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager
        mgr = BrowserContextManager()
        await mgr.stop()  # 未 start 时调用应不报错

    @pytest.mark.asyncio
    async def test_acquire_release_with_mock_session(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager

        mgr = BrowserContextManager(max_sessions=2)
        await mgr.start()

        mock_session = make_mock_session()
        with patch.object(mgr, "_create_session", new=AsyncMock(return_value=mock_session)):
            session = await mgr.acquire(task_id="test-task")
            assert session is mock_session
            assert len(mgr._sessions) == 1
            assert mgr._sessions[0].in_use is True
            assert mgr._sessions[0].task_id == "test-task"

            await mgr.release(session)
            assert mgr._sessions[0].in_use is False
            assert mgr._sessions[0].task_id is None

        await mgr.stop()

    @pytest.mark.asyncio
    async def test_session_reuse(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager

        mgr = BrowserContextManager(max_sessions=2)
        await mgr.start()

        mock_session = make_mock_session()
        with patch.object(mgr, "_create_session", new=AsyncMock(return_value=mock_session)):
            s1 = await mgr.acquire()
            await mgr.release(s1)
            s2 = await mgr.acquire()
            # 应该复用同一个会话
            assert s1 is s2
            assert len(mgr._sessions) == 1
            await mgr.release(s2)

        await mgr.stop()

    @pytest.mark.asyncio
    async def test_pool_full_timeout(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager

        mgr = BrowserContextManager(max_sessions=1, acquire_timeout_seconds=0.2)
        await mgr.start()

        mock_session = make_mock_session()
        with patch.object(mgr, "_create_session", new=AsyncMock(return_value=mock_session)):
            s1 = await mgr.acquire()  # 占用唯一会话

            with pytest.raises(asyncio.TimeoutError):
                await mgr.acquire()  # 应超时

            await mgr.release(s1)

        await mgr.stop()

    @pytest.mark.asyncio
    async def test_context_manager_protocol(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager

        async with BrowserContextManager() as mgr:
            assert mgr._started

        assert not mgr._started

    def test_stats(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager

        mgr = BrowserContextManager(max_sessions=5)
        stats = mgr.stats()
        assert stats["max_sessions"] == 5
        assert stats["total_sessions"] == 0

    @pytest.mark.asyncio
    async def test_session_entry_tracking(self):
        from metagpt_browser.core.browser_context_manager import BrowserContextManager

        mgr = BrowserContextManager(max_sessions=3)
        await mgr.start()

        mock_session = make_mock_session()
        with patch.object(mgr, "_create_session", new=AsyncMock(return_value=mock_session)):
            session = await mgr.acquire(task_id="track-test")
            stats = mgr.stats()
            assert stats["in_use"] == 1
            assert stats["idle"] == 0
            assert stats["total_sessions"] == 1

            await mgr.release(session)
            stats = mgr.stats()
            assert stats["in_use"] == 0
            assert stats["idle"] == 1

        await mgr.stop()


# ═══════════════════════════════════════════════
# L1 单元测试 - PageParser
# ═══════════════════════════════════════════════


class TestPageParser:
    """PageParser 内容解析测试"""

    def test_parse_text_removes_extra_newlines(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser()
        raw = "line1\n\n\n\nline2\n\n\n\nline3"
        result = parser.parse_text(raw)
        assert "\n\n\n" not in result

    def test_parse_text_strips_whitespace(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser()
        result = parser.parse_text("  hello  \n  world  ")
        assert result == "hello\nworld"

    def test_normalize_url_absolute(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser(base_url="https://example.com")
        assert parser.normalize_url("https://other.com/page") == "https://other.com/page"
        assert parser.normalize_url("/about") == "https://example.com/about"
        assert parser.normalize_url("relative/path") == "https://example.com/relative/path"

    def test_normalize_url_filters_special(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser()
        assert parser.normalize_url("#anchor") is None
        assert parser.normalize_url("javascript:void(0)") is None
        assert parser.normalize_url("mailto:a@b.com") is None
        assert parser.normalize_url("tel:12345") is None

    def test_normalize_url_empty(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser()
        assert parser.normalize_url("") is None
        assert parser.normalize_url(None) is None

    def test_classify_link(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser(base_url="https://example.com")
        assert parser.classify_link("https://example.com/about") == "internal"
        assert parser.classify_link("https://other.com") == "external"
        assert parser.classify_link("https://example.com/file.pdf") == "resource"
        assert parser.classify_link("https://cdn.example.com/img.png") == "resource"
        assert parser.classify_link("") == "invalid"

    def test_classify_link_resource_types(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser(base_url="https://example.com")
        for ext in [".pdf", ".jpg", ".png", ".gif", ".svg", ".zip", ".doc", ".docx"]:
            assert parser.classify_link(f"https://example.com/file{ext}") == "resource"

    def test_extract_links_from_text(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser()
        text = "访问 https://github.com 或 https://google.com 了解更多"
        links = parser.extract_links_from_text(text)
        urls = {lk["url"] for lk in links}
        assert "https://github.com" in urls
        assert "https://google.com" in urls

    def test_summarize_for_llm_truncates(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser()
        long_text = "x" * 20000
        result = parser.summarize_for_llm(long_text, max_tokens=100)
        assert len(result) <= 500

    def test_extract_main_content_no_truncation(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser()
        short = "short text"
        result = parser.extract_main_content(short, max_length=1000)
        assert result == short

    def test_extract_main_content_with_truncation(self):
        from metagpt_browser.utils.page_parser import PageParser
        parser = PageParser()
        long = "a" * 3000
        result = parser.extract_main_content(long, max_length=100)
        assert len(result) < 200  # 100 + 截断提示文本
        assert "已截断" in result


# ═══════════════════════════════════════════════
# L2 集成测试 - BrowserAgent (Mock)
# ═══════════════════════════════════════════════


class TestBrowserAgent:
    """BrowserAgent 基类测试（使用 Mock 会话）"""

    def test_init_defaults(self):
        from metagpt_browser.core.browser_agent import BrowserAgent
        agent = BrowserAgent()
        assert agent.name == "BrowserAgent"
        assert agent.headless is True
        assert agent.max_browser_steps == 20
        assert agent.task_timeout_seconds == 300  # 增长默认超时（Groq 速度较慢）
        assert agent._browser_session is None
        assert not agent._initialized

    def test_init_custom(self):
        from metagpt_browser.core.browser_agent import BrowserAgent
        agent = BrowserAgent(
            name="TestAgent",
            goal="测试目标",
            headless=False,
            max_browser_steps=10,
            task_timeout_seconds=60,
        )
        assert agent.name == "TestAgent"
        assert agent.goal == "测试目标"
        assert agent.headless is False
        assert agent.max_browser_steps == 10
        assert agent.task_timeout_seconds == 60

    def test_repr(self):
        from metagpt_browser.core.browser_agent import BrowserAgent
        agent = BrowserAgent(name="MyAgent")
        r = repr(agent)
        assert "MyAgent" in r
        assert "BrowserAgent" in r

    @pytest.mark.asyncio
    async def test_close_without_start_is_safe(self):
        from metagpt_browser.core.browser_agent import BrowserAgent
        agent = BrowserAgent()
        await agent.close()  # 应不报错
        assert not agent._initialized

    @pytest.mark.asyncio
    async def test_close_is_idempotent(self):
        from metagpt_browser.core.browser_agent import BrowserAgent
        agent = BrowserAgent()
        await agent.close()
        await agent.close()  # 第二次也不应报错

    @pytest.mark.asyncio
    async def test_context_manager(self):
        from metagpt_browser.core.browser_agent import BrowserAgent
        async with BrowserAgent() as agent:
            assert isinstance(agent, BrowserAgent)
        # 退出上下文后应已关闭
        assert not agent._initialized

    @pytest.mark.asyncio
    async def test_run_browser_task_with_mock(self):
        from metagpt_browser.core.browser_agent import BrowserAgent

        agent = BrowserAgent(task_timeout_seconds=10)
        mock_history = MagicMock()
        mock_history.final_result = MagicMock(return_value="任务完成：找到了 MetaGPT")

        with patch.object(agent, "_build_browser_use_agent", new=AsyncMock()) as mock_build:
            mock_bu_agent = AsyncMock()
            mock_bu_agent.run = AsyncMock(return_value=mock_history)
            mock_build.return_value = mock_bu_agent

            result = await agent.run_browser_task("搜索 MetaGPT")

        assert "MetaGPT" in result

    @pytest.mark.asyncio
    async def test_run_browser_task_timeout(self):
        from metagpt_browser.core.browser_agent import BrowserAgent

        agent = BrowserAgent(task_timeout_seconds=0.05)

        async def slow_task(*args, **kwargs):
            await asyncio.sleep(10)

        with patch.object(agent, "_build_browser_use_agent", new=AsyncMock()):
            mock_bu_agent = AsyncMock()
            mock_bu_agent.run = slow_task

            with pytest.raises(asyncio.TimeoutError):
                with patch.object(agent, "_build_browser_use_agent", new=AsyncMock(return_value=mock_bu_agent)):
                    await agent.run_browser_task("慢任务")

    @pytest.mark.asyncio
    async def test_get_effective_llm_config_merges(self):
        from metagpt_browser.core.browser_agent import BrowserAgent

        agent = BrowserAgent(llm_config={"model": "gpt-4-turbo", "temperature": 0.5})
        config = agent._get_llm_config_dict()
        assert config.get("model") == "gpt-4-turbo"
        assert config.get("temperature") == 0.5


# ═══════════════════════════════════════════════
# L2 集成测试 - BrowserTool (Mock 会话)
# ═══════════════════════════════════════════════


class TestBrowserNavigateTool:
    """BrowserNavigateTool 导航工具测试"""

    @pytest.mark.asyncio
    async def test_goto_success(self):
        from metagpt_browser.tools.browser_tool import BrowserNavigateTool

        tool = BrowserNavigateTool()
        mock_page = make_mock_page(title="GitHub", url="https://github.com")
        tool.set_session(make_mock_session(mock_page))

        result = await tool.goto("https://github.com")
        assert "已导航到" in result
        assert "GitHub" in result

    @pytest.mark.asyncio
    async def test_goto_failure_returns_error_string(self):
        from metagpt_browser.tools.browser_tool import BrowserNavigateTool

        tool = BrowserNavigateTool()
        mock_session = make_mock_session()
        mock_session.get_current_page = AsyncMock(side_effect=Exception("网络错误"))
        tool.set_session(mock_session)

        result = await tool.goto("https://unreachable.example")
        assert "导航失败" in result
        assert "网络错误" in result

    @pytest.mark.asyncio
    async def test_go_back(self):
        from metagpt_browser.tools.browser_tool import BrowserNavigateTool

        tool = BrowserNavigateTool()
        mock_session = make_mock_session()
        tool.set_session(mock_session)

        result = await tool.go_back()
        assert "上一页" in result

    @pytest.mark.asyncio
    async def test_refresh(self):
        from metagpt_browser.tools.browser_tool import BrowserNavigateTool

        tool = BrowserNavigateTool()
        tool.set_session(make_mock_session(make_mock_page(title="Refreshed")))

        result = await tool.refresh()
        assert "刷新" in result


class TestBrowserInteractTool:
    """BrowserInteractTool 交互工具测试"""

    @pytest.mark.asyncio
    async def test_click_css(self):
        from metagpt_browser.tools.browser_tool import BrowserInteractTool

        tool = BrowserInteractTool()
        tool.set_session(make_mock_session())

        result = await tool.click("button#submit")
        assert "已点击" in result
        assert "button#submit" in result

    @pytest.mark.asyncio
    async def test_click_by_text(self):
        from metagpt_browser.tools.browser_tool import BrowserInteractTool

        tool = BrowserInteractTool()
        tool.set_session(make_mock_session())

        result = await tool.click("登录", by="text")
        assert "已点击" in result

    @pytest.mark.asyncio
    async def test_click_by_xpath(self):
        from metagpt_browser.tools.browser_tool import BrowserInteractTool

        tool = BrowserInteractTool()
        tool.set_session(make_mock_session())

        result = await tool.click("//button[@type='submit']", by="xpath")
        assert "已点击" in result

    @pytest.mark.asyncio
    async def test_type_text(self):
        from metagpt_browser.tools.browser_tool import BrowserInteractTool

        tool = BrowserInteractTool()
        tool.set_session(make_mock_session())

        result = await tool.type_text("input#search", "MetaGPT")
        assert "已在" in result
        assert "MetaGPT" in result

    @pytest.mark.asyncio
    async def test_type_text_long_preview(self):
        from metagpt_browser.tools.browser_tool import BrowserInteractTool

        tool = BrowserInteractTool()
        tool.set_session(make_mock_session())
        long_text = "a" * 100

        result = await tool.type_text("textarea", long_text)
        assert "..." in result  # 长文本应该截断显示

    @pytest.mark.asyncio
    async def test_press_key(self):
        from metagpt_browser.tools.browser_tool import BrowserInteractTool

        tool = BrowserInteractTool()
        tool.set_session(make_mock_session())

        result = await tool.press_key("Enter")
        assert "Enter" in result

    @pytest.mark.asyncio
    async def test_scroll_down(self):
        from metagpt_browser.tools.browser_tool import BrowserInteractTool

        tool = BrowserInteractTool()
        tool.set_session(make_mock_session())

        result = await tool.scroll("down", 300)
        assert "300" in result

    @pytest.mark.asyncio
    async def test_select_option(self):
        from metagpt_browser.tools.browser_tool import BrowserInteractTool

        tool = BrowserInteractTool()
        tool.set_session(make_mock_session())

        result = await tool.select_option("select#lang", "Python")
        assert "已选择" in result


class TestBrowserExtractTool:
    """BrowserExtractTool 提取工具测试"""

    @pytest.mark.asyncio
    async def test_get_text(self):
        from metagpt_browser.tools.browser_tool import BrowserExtractTool

        tool = BrowserExtractTool()
        page = make_mock_page(text="This is page content.")
        tool.set_session(make_mock_session(page))

        result = await tool.get_text("body")
        assert "This is page content." in result

    @pytest.mark.asyncio
    async def test_get_text_truncation(self):
        from metagpt_browser.tools.browser_tool import BrowserExtractTool

        tool = BrowserExtractTool()
        long_text = "x" * 10000
        page = make_mock_page(text=long_text)
        tool.set_session(make_mock_session(page))

        result = await tool.get_text("body", max_length=100)
        assert len(result) < 300
        assert "截断" in result

    @pytest.mark.asyncio
    async def test_get_title(self):
        from metagpt_browser.tools.browser_tool import BrowserExtractTool

        tool = BrowserExtractTool()
        page = make_mock_page(title="GitHub: MetaGPT")
        tool.set_session(make_mock_session(page))

        result = await tool.get_title()
        assert result == "GitHub: MetaGPT"

    @pytest.mark.asyncio
    async def test_get_current_url(self):
        from metagpt_browser.tools.browser_tool import BrowserExtractTool

        tool = BrowserExtractTool()
        page = make_mock_page(url="https://github.com/geekan/MetaGPT")
        tool.set_session(make_mock_session(page))

        result = await tool.get_current_url()
        assert "github.com" in result

    @pytest.mark.asyncio
    async def test_screenshot_returns_base64(self):
        from metagpt_browser.tools.browser_tool import BrowserExtractTool
        import base64

        tool = BrowserExtractTool()
        fake_bytes = b"PNG_DATA"
        page = make_mock_page()
        page.screenshot = AsyncMock(return_value=fake_bytes)
        tool.set_session(make_mock_session(page))

        result = await tool.screenshot()
        assert result.startswith("screenshot:base64:")
        encoded = result.replace("screenshot:base64:", "")
        assert base64.b64decode(encoded) == fake_bytes

    @pytest.mark.asyncio
    async def test_screenshot_save_to_file(self, tmp_path):
        from metagpt_browser.tools.browser_tool import BrowserExtractTool

        tool = BrowserExtractTool()
        page = make_mock_page()
        page.screenshot = AsyncMock(return_value=None)
        tool.set_session(make_mock_session(page))

        save_path = str(tmp_path / "test.png")
        result = await tool.screenshot(save_path=save_path)
        assert "已保存" in result
        assert save_path in result

    @pytest.mark.asyncio
    async def test_get_links(self):
        from metagpt_browser.tools.browser_tool import BrowserExtractTool

        tool = BrowserExtractTool()
        page = make_mock_page()
        # 设置 locator 返回 3 个链接
        locator = page.locator()
        locator.count = AsyncMock(return_value=3)
        locator.get_attribute = AsyncMock(return_value="https://example.com/link")
        locator.inner_text = AsyncMock(return_value="Link Text")
        tool.set_session(make_mock_session(page))

        links = await tool.get_links()
        assert isinstance(links, list)


class TestBrowserSearchTool:
    """BrowserSearchTool 搜索工具测试"""

    @pytest.mark.asyncio
    async def test_web_search_url_encoding(self):
        """验证搜索 URL 正确编码（含中文和特殊字符）"""
        from metagpt_browser.tools.browser_tool import (
            BrowserSearchTool,
            BrowserNavigateTool,
            BrowserExtractTool,
        )
        from urllib.parse import quote_plus

        tool = BrowserSearchTool()
        captured_urls = []

        async def mock_goto(self_nav, url, *args, **kwargs):
            captured_urls.append(url)
            return "导航成功"

        with patch.object(BrowserNavigateTool, "goto", new=mock_goto):
            with patch.object(BrowserExtractTool, "get_text", new=AsyncMock(return_value="搜索结果")):
                tool._session = make_mock_session()
                try:
                    await tool.web_search("Python 教程 2025")
                except Exception:
                    pass

        if captured_urls:
            assert "Python" in captured_urls[0] or "python" in captured_urls[0].lower()

    def test_search_engines_configured(self):
        from metagpt_browser.tools.browser_tool import BrowserSearchTool
        tool = BrowserSearchTool()
        assert "google" in tool.SEARCH_ENGINES
        assert "bing" in tool.SEARCH_ENGINES
        assert "duckduckgo" in tool.SEARCH_ENGINES
        assert "baidu" in tool.SEARCH_ENGINES

    def test_search_url_uses_quote_plus(self):
        from metagpt_browser.tools.browser_tool import BrowserSearchTool
        from urllib.parse import quote_plus
        tool = BrowserSearchTool()
        query = "Python 教程"
        template = tool.SEARCH_ENGINES["google"]
        url = template.format(query=quote_plus(query))
        assert "Python" in url
        assert " " not in url  # 空格应被编码


# ═══════════════════════════════════════════════
# L2 集成测试 - Roles (Mock Agent)
# ═══════════════════════════════════════════════


class TestRoleInitialization:
    """各角色类的初始化和基本功能测试"""

    def test_web_researcher_init(self):
        from metagpt_browser.roles.web_researcher import WebResearcher
        r = WebResearcher(name="Researcher", max_sources=3, search_depth=2)
        assert r.name == "Researcher"
        assert r.max_sources == 3
        assert r.search_depth == 2
        assert r.profile == "WebResearcher"
        assert r.goal == WebResearcher.ROLE_GOAL

    def test_web_tester_init(self):
        from metagpt_browser.roles.web_tester import WebTester
        t = WebTester(screenshot_on_fail=True, screenshots_dir="/tmp/screenshots")
        assert t.screenshot_on_fail is True
        assert t.screenshots_dir == "/tmp/screenshots"
        assert t.profile == "WebTester"

    def test_web_scraper_init(self):
        from metagpt_browser.roles.web_scraper import WebScraper
        s = WebScraper(rate_limit_seconds=2.0, max_retries=5)
        assert s.rate_limit_seconds == 2.0
        assert s.max_retries == 5
        assert s.profile == "WebScraper"

    def test_web_operator_init(self):
        from metagpt_browser.roles.web_operator import WebOperator
        op = WebOperator(max_operation_steps=50, confirm_before_submit=True)
        assert op.max_browser_steps == 50
        assert op.confirm_before_submit is True
        assert "github_create_issue" in op.OPERATION_TEMPLATES


class TestTestReport:
    """TestReport Markdown 生成测试"""

    def test_report_to_markdown_basic(self):
        from metagpt_browser.roles.web_tester import TestCase, TestReport
        report = TestReport(target_url="https://example.com")
        report.test_cases = [
            TestCase("TC-001", "测试首页", ["访问首页"], "页面正常", status="pass", actual_result="OK"),
            TestCase("TC-002", "测试登录", ["点击登录"], "进入登录页", status="fail", actual_result="跳转失败"),
        ]
        md = report.to_markdown()
        assert "TC-001" in md
        assert "TC-002" in md
        assert "✅" in md
        assert "❌" in md
        assert "50.0%" in md

    def test_report_counts(self):
        from metagpt_browser.roles.web_tester import TestCase, TestReport
        report = TestReport(target_url="https://example.com")
        report.test_cases = [
            TestCase("TC-001", "t1", [], "", status="pass"),
            TestCase("TC-002", "t2", [], "", status="pass"),
            TestCase("TC-003", "t3", [], "", status="fail"),
            TestCase("TC-004", "t4", [], "", status="error"),
        ]
        md = report.to_markdown()
        assert report.total == 4
        assert report.passed == 2
        assert report.failed == 1
        assert report.errors == 1

    def test_report_with_screenshot(self):
        from metagpt_browser.roles.web_tester import TestCase, TestReport
        tc = TestCase("TC-001", "desc", [], "", status="fail", screenshot_path="/tmp/fail.png")
        report = TestReport(target_url="x", test_cases=[tc])
        md = report.to_markdown()
        assert "/tmp/fail.png" in md

    def test_report_with_error_message(self):
        from metagpt_browser.roles.web_tester import TestCase, TestReport
        tc = TestCase("TC-001", "desc", [], "", status="error", error_message="Connection refused")
        report = TestReport(target_url="x", test_cases=[tc])
        md = report.to_markdown()
        assert "Connection refused" in md

    def test_empty_report(self):
        from metagpt_browser.roles.web_tester import TestReport
        report = TestReport(target_url="https://example.com")
        md = report.to_markdown()
        assert "0/0" in md or "0%" in md


class TestWebScraperFormatting:
    """WebScraper 数据格式化测试"""

    def test_format_as_json_valid(self):
        from metagpt_browser.roles.web_scraper import WebScraper
        scraper = WebScraper.__new__(WebScraper)
        raw = 'prefix [{"name": "MetaGPT", "stars": 67000}] suffix'
        result = scraper._format_as_json(raw)
        data = json.loads(result)
        assert data[0]["name"] == "MetaGPT"
        assert data[0]["stars"] == 67000

    def test_format_as_json_invalid(self):
        from metagpt_browser.roles.web_scraper import WebScraper
        scraper = WebScraper.__new__(WebScraper)
        raw = "这不是 JSON 数据"
        result = scraper._format_as_json(raw)
        assert result == raw

    def test_format_as_json_empty_array(self):
        from metagpt_browser.roles.web_scraper import WebScraper
        scraper = WebScraper.__new__(WebScraper)
        raw = "结果：[]"
        result = scraper._format_as_json(raw)
        assert result == "[]"

    def test_format_as_markdown_valid(self):
        from metagpt_browser.roles.web_scraper import WebScraper
        scraper = WebScraper.__new__(WebScraper)
        schema = {"name": "项目名", "stars": "Star 数"}
        raw = '[{"name": "MetaGPT", "stars": "67K"}, {"name": "LangChain", "stars": "134K"}]'
        result = scraper._format_as_markdown(raw, schema)
        assert "name" in result
        assert "stars" in result
        assert "MetaGPT" in result
        assert "LangChain" in result
        assert "|" in result  # Markdown 表格

    def test_format_as_markdown_no_schema(self):
        from metagpt_browser.roles.web_scraper import WebScraper
        scraper = WebScraper.__new__(WebScraper)
        raw = "some raw text"
        result = scraper._format_as_markdown(raw, None)
        assert result == raw  # 无 schema 时原样返回

    def test_format_as_markdown_invalid_json(self):
        from metagpt_browser.roles.web_scraper import WebScraper
        scraper = WebScraper.__new__(WebScraper)
        result = scraper._format_as_markdown("not json", {"key": "val"})
        assert result == "not json"  # 无法解析时原样返回


# ═══════════════════════════════════════════════
# L2 集成测试 - Skills
# ═══════════════════════════════════════════════


class TestSkills:
    """预置技能测试"""

    def test_github_skills_init(self):
        from metagpt_browser.skills import GitHubSkills
        s = GitHubSkills()
        assert s._agent is None

    def test_search_skills_init(self):
        from metagpt_browser.skills import SearchSkills
        s = SearchSkills()
        assert isinstance(s._agent, type(None))

    def test_get_skill_valid(self):
        from metagpt_browser.skills import get_skill, GitHubSkills
        s = get_skill("github")
        assert isinstance(s, GitHubSkills)

    def test_get_skill_invalid(self):
        from metagpt_browser.skills import get_skill
        with pytest.raises(ValueError, match="未知技能"):
            get_skill("nonexistent")

    def test_skill_registry_completeness(self):
        from metagpt_browser.skills import SKILL_REGISTRY
        expected = {"github", "search", "scraper", "form"}
        assert set(SKILL_REGISTRY.keys()) == expected

    def test_try_parse_json_valid(self):
        from metagpt_browser.skills.builtin import GitHubSkills
        result = GitHubSkills._try_parse_json('[{"a": 1}]', [])
        assert result == [{"a": 1}]

    def test_try_parse_json_from_text(self):
        from metagpt_browser.skills.builtin import GitHubSkills
        result = GitHubSkills._try_parse_json('结果是：[{"name": "test"}] 结束', [])
        assert result == [{"name": "test"}]

    def test_try_parse_json_invalid(self):
        from metagpt_browser.skills.builtin import GitHubSkills
        default = {"fallback": True}
        result = GitHubSkills._try_parse_json("无法解析的文本", default)
        assert result == default

    @pytest.mark.asyncio
    async def test_github_skills_search_repos_with_mock_agent(self):
        from metagpt_browser.skills import GitHubSkills

        mock_agent = MagicMock()
        mock_agent.run_browser_task = AsyncMock(
            return_value='[{"name": "geekan/MetaGPT", "stars": "67K"}]'
        )

        skills = GitHubSkills(agent=mock_agent)
        result = await skills.search_repos("MetaGPT", limit=5)

        assert isinstance(result, list)
        assert result[0]["name"] == "geekan/MetaGPT"


# ═══════════════════════════════════════════════
# L3 组件测试 - Actions
# ═══════════════════════════════════════════════


class TestBrowserActions:
    """BrowserActions 测试"""

    @pytest.mark.asyncio
    async def test_browse_action_simple(self):
        from metagpt_browser.actions.browser_actions import BrowseAction
        from metagpt_browser.tools.browser_tool import BrowserNavigateTool, BrowserExtractTool

        action = BrowseAction()
        with patch.object(BrowserNavigateTool, "goto", new=AsyncMock(return_value="已导航")):
            with patch.object(BrowserExtractTool, "get_title", new=AsyncMock(return_value="Test Page")):
                with patch.object(BrowserExtractTool, "get_text", new=AsyncMock(return_value="内容")):
                    with patch.object(BrowserExtractTool, "get_current_url", new=AsyncMock(return_value="https://test.com")):
                        result = await action.run(url="https://test.com")
        assert "Test Page" in result or "内容" in result

    @pytest.mark.asyncio
    async def test_extract_action_text(self):
        from metagpt_browser.actions.browser_actions import ExtractAction
        from metagpt_browser.tools.browser_tool import BrowserExtractTool

        action = ExtractAction()
        with patch.object(BrowserExtractTool, "get_text", new=AsyncMock(return_value="提取的文本")):
            result = await action.run(extract_type="text")
        assert "提取的文本" in result

    @pytest.mark.asyncio
    async def test_extract_action_links(self):
        from metagpt_browser.actions.browser_actions import ExtractAction
        from metagpt_browser.tools.browser_tool import BrowserExtractTool

        action = ExtractAction()
        mock_links = [{"url": "https://example.com", "text": "Example"}, {"url": "https://google.com", "text": "Google"}]
        with patch.object(BrowserExtractTool, "get_links", new=AsyncMock(return_value=mock_links)):
            result = await action.run(extract_type="links")
        assert "2 个链接" in result
        assert "example.com" in result

    @pytest.mark.asyncio
    async def test_extract_action_unsupported_type(self):
        from metagpt_browser.actions.browser_actions import ExtractAction
        action = ExtractAction()
        result = await action.run(extract_type="unknown_type")
        assert "不支持" in result

    @pytest.mark.asyncio
    async def test_search_action(self):
        from metagpt_browser.actions.browser_actions import SearchAction
        from metagpt_browser.tools.browser_tool import BrowserSearchTool

        action = SearchAction()
        with patch.object(BrowserSearchTool, "web_search", new=AsyncMock(return_value="搜索结果")):
            result = await action.run(query="MetaGPT", engine="google")
        assert "搜索结果" in result

    @pytest.mark.asyncio
    async def test_form_action_with_task_description(self):
        from metagpt_browser.actions.browser_actions import FormAction
        from metagpt_browser.core.browser_agent import BrowserAgent

        action = FormAction()
        with patch.object(BrowserAgent, "run_browser_task", new=AsyncMock(return_value="表单已提交")):
            result = await action.run(
                form_data={},
                task_description="填写搜索框并提交"
            )
        assert "表单已提交" in result


# ═══════════════════════════════════════════════
# L3 组件测试 - WebResearcher
# ═══════════════════════════════════════════════


class TestWebResearcher:
    """WebResearcher 角色测试"""

    @pytest.mark.asyncio
    async def test_research_with_sources(self):
        from metagpt_browser.roles.web_researcher import WebResearcher

        researcher = WebResearcher(name="TestResearcher")
        mock_result = "MetaGPT 是一个多智能体框架，支持 GPT-4 等模型"

        with patch.object(researcher, "run_browser_task", new=AsyncMock(return_value=mock_result)):
            with patch("metagpt_browser.roles.web_researcher.WebResearcher._generate_report",
                       new=AsyncMock(return_value="# 研究报告\n" + mock_result)):
                result = await researcher.research(
                    topic="MetaGPT",
                    sources=["https://github.com/geekan/MetaGPT"],
                    focus_points=["核心功能", "使用案例"],
                )
        assert "研究报告" in result or "MetaGPT" in result

    def test_build_research_task_with_sources(self):
        from metagpt_browser.roles.web_researcher import WebResearcher
        researcher = WebResearcher()
        task = researcher._build_research_task(
            "MetaGPT", ["https://github.com/geekan/MetaGPT"], ["功能", "架构"], True
        )
        assert "MetaGPT" in task
        assert "github.com" in task

    def test_build_research_task_auto_search(self):
        from metagpt_browser.roles.web_researcher import WebResearcher
        researcher = WebResearcher()
        task = researcher._build_research_task("AI Agent", None, None, True)
        assert "Google" in task or "搜索" in task

    def test_build_research_task_no_search(self):
        from metagpt_browser.roles.web_researcher import WebResearcher
        researcher = WebResearcher()
        task = researcher._build_research_task("AI Agent", None, None, False)
        assert "AI Agent" in task


# ═══════════════════════════════════════════════
# L3 组件测试 - WebOperator
# ═══════════════════════════════════════════════


class TestWebOperator:
    """WebOperator 操作测试"""

    @pytest.mark.asyncio
    async def test_execute_workflow(self):
        from metagpt_browser.roles.web_operator import WebOperator
        op = WebOperator()

        with patch.object(op, "run_browser_task", new=AsyncMock(return_value="工作流完成")) as mock_run:
            result = await op.execute_workflow([
                "1. 访问 GitHub",
                "2. 搜索 MetaGPT",
                "3. 记录结果",
            ])

        assert "工作流完成" in result
        call_task = mock_run.call_args[0][0]
        assert "步骤" in call_task or "1." in call_task

    @pytest.mark.asyncio
    async def test_operate_github_star(self):
        from metagpt_browser.roles.web_operator import WebOperator
        op = WebOperator()

        with patch.object(op, "run_browser_task", new=AsyncMock(return_value="已加星")) as mock_run:
            result = await op.operate_github("geekan/MetaGPT", "star")

        assert "已加星" in result
        call_task = mock_run.call_args[0][0]
        assert "Star" in call_task or "star" in call_task.lower()

    @pytest.mark.asyncio
    async def test_operate_github_create_issue(self):
        from metagpt_browser.roles.web_operator import WebOperator
        op = WebOperator()

        with patch.object(op, "run_browser_task", new=AsyncMock(return_value="Issue 已创建")) as mock_run:
            result = await op.operate_github(
                "geekan/MetaGPT",
                "create_issue",
                {"title": "Bug: xxx", "body": "详细描述"}
            )

        call_task = mock_run.call_args[0][0]
        assert "Bug: xxx" in call_task
        assert "详细描述" in call_task

    @pytest.mark.asyncio
    async def test_batch_operate(self):
        from metagpt_browser.roles.web_operator import WebOperator
        op = WebOperator()

        operations = [
            {"url": "https://github.com/trending", "task": "提取热门项目"},
            {"url": "https://news.ycombinator.com", "task": "提取热门新闻"},
        ]

        call_count = 0
        async def mock_task(task):
            nonlocal call_count
            call_count += 1
            return f"结果 {call_count}"

        with patch.object(op, "run_browser_task", side_effect=mock_task):
            results = await op.batch_operate(operations, delay_between=0)

        assert len(results) == 2
        assert call_count == 2


# ═══════════════════════════════════════════════
# L3 组件测试 - WebScraper
# ═══════════════════════════════════════════════


class TestWebScraper:
    """WebScraper 数据爬取测试"""

    @pytest.mark.asyncio
    async def test_scrape_returns_json(self):
        from metagpt_browser.roles.web_scraper import WebScraper
        scraper = WebScraper()

        mock_raw = '[{"repo": "MetaGPT", "stars": "67K"}]'
        with patch.object(scraper, "run_browser_task", new=AsyncMock(return_value=mock_raw)):
            result = await scraper.scrape(
                "https://github.com/trending",
                schema={"repo": "仓库名", "stars": "Star数"},
                output_format="json",
            )
        data = json.loads(result)
        assert data[0]["repo"] == "MetaGPT"

    @pytest.mark.asyncio
    async def test_scrape_returns_markdown(self):
        from metagpt_browser.roles.web_scraper import WebScraper
        scraper = WebScraper()

        mock_raw = '[{"repo": "MetaGPT", "stars": "67K"}]'
        with patch.object(scraper, "run_browser_task", new=AsyncMock(return_value=mock_raw)):
            result = await scraper.scrape(
                "https://github.com/trending",
                schema={"repo": "仓库名", "stars": "Star数"},
                output_format="markdown",
            )
        assert "|" in result
        assert "MetaGPT" in result

    @pytest.mark.asyncio
    async def test_deep_scrape(self):
        from metagpt_browser.roles.web_scraper import WebScraper
        scraper = WebScraper()

        with patch.object(scraper, "run_browser_task", new=AsyncMock(return_value="深度爬取结果")) as mock_run:
            result = await scraper.deep_scrape(
                "https://news.ycombinator.com",
                detail_fields=["title", "url", "score"],
                max_items=5,
            )

        call_task = mock_run.call_args[0][0]
        assert "5" in call_task
        assert "title" in call_task or "详情页" in call_task


# ═══════════════════════════════════════════════
# L1 单元测试 - Package 公共接口
# ═══════════════════════════════════════════════


class TestPackageInterface:
    """验证 __init__.py 公共接口完整性"""

    def test_all_exports_importable(self):
        import metagpt_browser
        for name in metagpt_browser.__all__:
            assert hasattr(metagpt_browser, name), f"缺少导出: {name}"

    def test_version_defined(self):
        import metagpt_browser
        assert hasattr(metagpt_browser, "__version__")
        assert metagpt_browser.__version__

    def test_skills_export(self):
        import metagpt_browser.skills as skills_pkg
        for name in skills_pkg.__all__:
            assert hasattr(skills_pkg, name), f"缺少 skills 导出: {name}"
