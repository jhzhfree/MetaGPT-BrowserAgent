"""
BrowserTool: 将 browser-use 核心操作注册为 MetaGPT 工具

通过 MetaGPT 的 @register_tool 装饰器将浏览器操作注册到全局工具注册表，
使 MetaGPT 的所有 DataInterpreter / RoleZero 等角色均可调用。

注册的工具列表：
- BrowserNavigateTool.goto         - 导航到 URL
- BrowserNavigateTool.go_back      - 返回上一页
- BrowserNavigateTool.go_forward   - 前进下一页
- BrowserNavigateTool.refresh      - 刷新页面
- BrowserInteractTool.click        - 点击元素
- BrowserInteractTool.type_text    - 输入文本
- BrowserInteractTool.scroll       - 滚动页面
- BrowserInteractTool.hover        - 悬停元素
- BrowserInteractTool.press_key    - 键盘按键
- BrowserInteractTool.select_option- 下拉框选择
- BrowserExtractTool.get_text      - 提取页面文本
- BrowserExtractTool.get_links     - 提取页面链接
- BrowserExtractTool.screenshot    - 截取页面截图
- BrowserExtractTool.get_title     - 获取页面标题
- BrowserExtractTool.get_current_url - 获取当前 URL
- BrowserExtractTool.get_html      - 获取 HTML 源码
- BrowserSearchTool.web_search     - 网页搜索（Google/Bing）
- BrowserSearchTool.search_and_open- 搜索并打开第一个结果
"""

from __future__ import annotations

import asyncio
import base64
import logging
from typing import Any, Optional
from urllib.parse import quote_plus

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# 内部辅助：懒获取浏览器会话（实例级，非模块全局）
# ─────────────────────────────────────────────


class _SessionMixin:
    """
    为工具类提供浏览器会话懒加载能力。

    默认使用全局共享 session（所有工具操作同一页面），
    也支持手动注入独立 session（测试用）。
    """

    # 全局共享 session（所有工具实例共用同一个浏览页面）
    _global_session: Any = None
    _global_session_lock: Optional[asyncio.Lock] = None

    def __init__(self):
        self._session = None  # 手动注入时使用
        self._use_global = True  # 默认使用全局共享 session

    def set_session(self, session: Any) -> None:
        """手动注入会话（测试用 / 独立 session 模式）"""
        self._session = session
        self._use_global = False

    @classmethod
    def _get_lock(cls) -> asyncio.Lock:
        """懒初始化锁（避免在模块导入时创建 event loop）"""
        if cls._global_session_lock is None:
            cls._global_session_lock = asyncio.Lock()
        return cls._global_session_lock

    @classmethod
    def reset_global_session(cls) -> None:
        """重置全局共享 session（测试用）"""
        cls._global_session = None

    async def _get_session(self) -> Any:
        """获取浏览器会话：优先使用全局共享 session"""
        # 手动注入模式
        if not self._use_global and self._session is not None:
            return self._session

        # 全局共享模式
        if _SessionMixin._global_session is not None:
            return _SessionMixin._global_session

        async with self._get_lock():
            if _SessionMixin._global_session is not None:
                return _SessionMixin._global_session

            from metagpt_browser.core.browser_context_manager import BrowserContextManager

            mgr = BrowserContextManager.get_instance()
            await mgr.start()
            _SessionMixin._global_session = await mgr.acquire(task_id="global-browser-tool")
            logger.info("全局浏览器会话已创建（所有工具共享）")

        return _SessionMixin._global_session


# ─────────────────────────────────────────────
# 工具类定义
# ─────────────────────────────────────────────


class BrowserNavigateTool(_SessionMixin):
    """
    浏览器导航工具集

    提供页面导航相关操作，注册到 MetaGPT 工具注册表后，
    可被 DataInterpreter 等角色在代码执行中直接调用。
    """

    def __init__(self):
        super().__init__()

    async def goto(self, url: str, wait_until: str = "domcontentloaded") -> str:
        """
        导航到指定 URL

        Args:
            url: 目标页面地址，如 "https://github.com"
            wait_until: 等待条件："domcontentloaded"（默认）、"load"、"networkidle"

        Returns:
            str: 当前页面的标题和 URL

        Example:
            >>> tool = BrowserNavigateTool()
            >>> await tool.goto("https://github.com/trending")
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            await page.goto(url, wait_until=wait_until, timeout=30_000)
            title = await page.title()
            return f"已导航到: {url}\n页面标题: {title}"
        except Exception as e:
            logger.warning(f"导航失败 {url}: {e}")
            return f"导航失败: {url}\n错误: {type(e).__name__}: {e}"

    async def go_back(self) -> str:
        """
        返回浏览历史上一页

        Returns:
            str: 操作结果描述
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            response = await page.go_back(wait_until="domcontentloaded", timeout=15_000)
            if response is None:
                return "无法返回上一页（已是第一页）"
            return f"已返回上一页: {page.url}"
        except Exception as e:
            return f"返回上一页失败: {type(e).__name__}: {e}"

    async def go_forward(self) -> str:
        """
        前进到浏览历史下一页

        Returns:
            str: 操作结果描述
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            response = await page.go_forward(wait_until="domcontentloaded", timeout=15_000)
            if response is None:
                return "无法前进到下一页（已是最后一页）"
            return f"已前进到下一页: {page.url}"
        except Exception as e:
            return f"前进失败: {type(e).__name__}: {e}"

    async def refresh(self) -> str:
        """
        刷新当前页面

        Returns:
            str: 刷新后的页面信息
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            await page.reload(wait_until="domcontentloaded", timeout=30_000)
            title = await page.title()
            return f"页面已刷新\n当前: {page.url}\n标题: {title}"
        except Exception as e:
            return f"刷新失败: {type(e).__name__}: {e}"


class BrowserInteractTool(_SessionMixin):
    """
    浏览器交互工具集

    提供元素点击、文本输入、滚动等交互操作，
    支持 CSS 选择器、XPath、文本内容等多种元素定位方式。
    """

    def __init__(self):
        super().__init__()

    async def click(self, selector: str, by: str = "css", timeout: int = 10_000) -> str:
        """
        点击页面元素

        Args:
            selector: 元素选择器，支持 CSS 选择器、XPath、文本内容
            by: 定位方式，可选 "css"（默认）、"xpath"、"text"、"role"
            timeout: 等待元素出现的超时毫秒数

        Returns:
            str: 点击结果描述

        Example:
            >>> tool = BrowserInteractTool()
            >>> await tool.click("button#submit")
            >>> await tool.click("//button[@type='submit']", by="xpath")
            >>> await tool.click("登录", by="text")
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            if by == "xpath":
                locator = page.locator(f"xpath={selector}")
            elif by == "text":
                locator = page.get_by_text(selector).first
            elif by == "role":
                locator = page.get_by_role(selector)
            else:
                locator = page.locator(selector)
            await locator.click(timeout=timeout)
            return f"已点击元素: {selector} (by={by})"
        except Exception as e:
            return f"点击元素失败: {selector}\n错误: {type(e).__name__}: {e}"

    async def type_text(self, selector: str, text: str, clear_first: bool = True, delay: int = 0) -> str:
        """
        在元素中输入文本

        Args:
            selector: 输入框的 CSS 选择器
            text: 要输入的文本内容
            clear_first: 是否先清空输入框（默认 True）
            delay: 每个字符之间的延迟毫秒数（模拟人工输入，0=无延迟）

        Returns:
            str: 输入结果描述

        Example:
            >>> tool = BrowserInteractTool()
            >>> await tool.type_text("input[name='q']", "MetaGPT browser-use integration")
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            locator = page.locator(selector).first
            await locator.wait_for(state="visible", timeout=10_000)
            if clear_first:
                await locator.clear()
            if delay > 0:
                await locator.type(text, delay=delay)
            else:
                await locator.fill(text)
            preview = text[:50] + ('...' if len(text) > 50 else '')
            return f"已在 {selector} 输入: {preview}"
        except Exception as e:
            return f"输入文本失败: {selector}\n错误: {type(e).__name__}: {e}"

    async def scroll(self, direction: str = "down", pixels: int = 500, selector: Optional[str] = None) -> str:
        """
        滚动当前页面或指定元素

        Args:
            direction: 滚动方向，"down"（默认）、"up"、"left"、"right"
            pixels: 滚动像素数（默认 500）
            selector: 若指定，则滚动该元素而非整个页面

        Returns:
            str: 滚动结果描述
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            direction_map = {
                "down": (0, pixels),
                "up": (0, -pixels),
                "right": (pixels, 0),
                "left": (-pixels, 0),
            }
            dx, dy = direction_map.get(direction, (0, pixels))

            if selector:
                await page.locator(selector).scroll_into_view_if_needed()
                await page.evaluate(
                    f"document.querySelector('{selector}').scrollBy({dx}, {dy})"
                )
            else:
                await page.evaluate(f"window.scrollBy({dx}, {dy})")

            return f"页面已向 {direction} 滚动 {pixels}px"
        except Exception as e:
            return f"滚动失败: {type(e).__name__}: {e}"

    async def hover(self, selector: str) -> str:
        """
        鼠标悬停在元素上（触发 hover 效果/下拉菜单等）

        Args:
            selector: CSS 选择器

        Returns:
            str: 悬停结果描述
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            await page.locator(selector).hover()
            return f"已悬停在元素: {selector}"
        except Exception as e:
            return f"悬停失败: {selector}\n错误: {type(e).__name__}: {e}"

    async def press_key(self, key: str, selector: Optional[str] = None) -> str:
        """
        按下键盘按键

        Args:
            key: 按键名称，如 "Enter"、"Escape"、"Tab"、"ArrowDown"、"Control+a"
            selector: 若指定，先聚焦到该元素再按键

        Returns:
            str: 按键结果描述
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            if selector:
                await page.locator(selector).press(key)
            else:
                await page.keyboard.press(key)
            return f"已按下按键: {key}"
        except Exception as e:
            return f"按键失败: {key}\n错误: {type(e).__name__}: {e}"

    async def select_option(self, selector: str, value: str) -> str:
        """
        选择下拉框选项（自动尝试 value → label 两种匹配方式）

        Args:
            selector: select 元素的 CSS 选择器
            value: 选项的 value 或文本内容

        Returns:
            str: 选择结果描述
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            # 优先尝试按 value 选择
            try:
                await page.select_option(selector, value=value)
            except Exception:
                # 回退：按 label 选择
                await page.select_option(selector, label=value)
            return f"已选择选项: {value}"
        except Exception as e:
            return f"选择选项失败: {selector} = {value}\n错误: {type(e).__name__}: {e}"

    async def wait_for_element(
        self,
        selector: str,
        state: str = "visible",
        timeout: int = 10_000,
    ) -> str:
        """
        等待元素出现

        Args:
            selector: CSS 选择器
            state: 等待状态："visible"、"hidden"、"attached"、"detached"
            timeout: 超时毫秒数

        Returns:
            str: 等待结果
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            await page.locator(selector).wait_for(state=state, timeout=timeout)
            return f"元素已出现: {selector} (state={state})"
        except Exception as e:
            return f"等待元素超时: {selector}\n错误: {type(e).__name__}: {e}"


class BrowserExtractTool(_SessionMixin):
    """
    页面内容提取工具集

    从当前页面提取文本、链接、截图等信息，
    支持全页面提取和选择器定向提取。
    """

    def __init__(self):
        super().__init__()

    async def get_text(self, selector: str = "body", max_length: int = 5000) -> str:
        """
        提取页面元素的文本内容

        Args:
            selector: CSS 选择器（默认 "body" 提取全页面文本）
            max_length: 最大返回字符数（默认 5000）

        Returns:
            str: 提取到的文本内容

        Example:
            >>> tool = BrowserExtractTool()
            >>> text = await tool.get_text("article.main-content")
            >>> title = await tool.get_text("h1")
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            element = page.locator(selector).first
            text = await element.inner_text(timeout=10_000)
            if len(text) > max_length:
                text = text[:max_length] + f"\n... [内容已截断，完整内容共 {len(text)} 字符]"
            return text
        except Exception as e:
            return f"提取文本失败: {selector}\n错误: {type(e).__name__}: {e}"

    async def get_links(
        self,
        selector: str = "a",
        include_text: bool = True,
        max_count: int = 100,
    ) -> list[dict]:
        """
        提取页面中的链接

        Args:
            selector: 链接元素的 CSS 选择器（默认 "a"）
            include_text: 是否包含链接文本（默认 True）
            max_count: 最大提取数量（默认 100）

        Returns:
            list[dict]: 链接列表，每项包含 url 和可选 text
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            elements = page.locator(selector)
            count = await elements.count()
            links = []

            for i in range(min(count, max_count)):
                el = elements.nth(i)
                href = await el.get_attribute("href")
                if href:
                    item: dict = {"url": href}
                    if include_text:
                        try:
                            item["text"] = (await el.inner_text()).strip()
                        except Exception:
                            item["text"] = ""
                    links.append(item)

            return links
        except Exception as e:
            logger.error(f"提取链接失败: {type(e).__name__}: {e}")
            return []

    async def screenshot(
        self,
        save_path: Optional[str] = None,
        full_page: bool = True,
        selector: Optional[str] = None,
    ) -> str:
        """
        截取当前页面截图（或指定元素截图）

        Args:
            save_path: 截图保存路径（可选，默认返回 base64 编码）
            full_page: 是否截取完整页面（默认 True）
            selector: 截取特定元素（可选）

        Returns:
            str: 截图路径或 "screenshot:base64:..." 格式的编码数据
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()

            if selector:
                img_bytes = await page.locator(selector).screenshot()
            elif save_path:
                await page.screenshot(path=save_path, full_page=full_page)
                return f"截图已保存: {save_path}"
            else:
                img_bytes = await page.screenshot(full_page=full_page)

            if save_path and selector:
                with open(save_path, "wb") as f:
                    f.write(img_bytes)
                return f"截图已保存: {save_path}"

            b64 = base64.b64encode(img_bytes).decode()
            return f"screenshot:base64:{b64}"
        except Exception as e:
            return f"截图失败: {type(e).__name__}: {e}"

    async def get_title(self) -> str:
        """
        获取当前页面标题

        Returns:
            str: 页面标题
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            return await page.title()
        except Exception as e:
            return f"获取标题失败: {type(e).__name__}: {e}"

    async def get_current_url(self) -> str:
        """
        获取当前页面 URL

        Returns:
            str: 当前 URL
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            return page.url
        except Exception as e:
            return f"获取 URL 失败: {type(e).__name__}: {e}"

    async def get_html(self, selector: str = "html", max_length: int = 10_000) -> str:
        """
        获取页面 HTML 源码（或指定元素的 HTML）

        Args:
            selector: CSS 选择器
            max_length: 最大字符数

        Returns:
            str: HTML 内容
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            html = await page.locator(selector).first.inner_html()
            if len(html) > max_length:
                html = html[:max_length] + f"\n... [已截断，完整 HTML 共 {len(html)} 字符]"
            return html
        except Exception as e:
            return f"获取 HTML 失败: {type(e).__name__}: {e}"

    async def get_attribute(self, selector: str, attribute: str) -> str:
        """
        获取元素属性值

        Args:
            selector: CSS 选择器
            attribute: 属性名，如 "href"、"src"、"value"

        Returns:
            str: 属性值
        """
        session = await self._get_session()
        try:
            page = await session.get_current_page()
            value = await page.locator(selector).first.get_attribute(attribute)
            return value or f"元素 {selector} 的 {attribute} 属性为空"
        except Exception as e:
            return f"获取属性失败: {selector}[{attribute}]\n错误: {type(e).__name__}: {e}"


class BrowserSearchTool(_SessionMixin):
    """
    智能搜索工具集

    基于浏览器实现真实的网页搜索，支持 Google/Bing/DuckDuckGo 搜索引擎，
    并能提取搜索结果摘要，供 MetaGPT 角色进行信息收集。
    """

    SEARCH_ENGINES = {
        "google": "https://www.google.com/search?q={query}",
        "bing": "https://www.bing.com/search?q={query}",
        "duckduckgo": "https://duckduckgo.com/?q={query}",
        "baidu": "https://www.baidu.com/s?wd={query}",
    }

    def __init__(self):
        super().__init__()

    async def web_search(
        self,
        query: str,
        engine: str = "google",
        max_results: int = 10,
    ) -> str:
        """
        执行网页搜索并返回结果摘要

        Args:
            query: 搜索关键词（支持中文，自动 URL 编码）
            engine: 搜索引擎，"google"（默认）、"bing"、"duckduckgo"、"baidu"
            max_results: 最大结果数（默认 10）

        Returns:
            str: 搜索结果的文本摘要（标题 + 摘要 + 链接）

        Example:
            >>> tool = BrowserSearchTool()
            >>> results = await tool.web_search("MetaGPT 多智能体框架 2025")
        """
        nav = BrowserNavigateTool()
        nav.set_session(await self._get_session())
        extract = BrowserExtractTool()
        extract.set_session(await self._get_session())

        # 正确 URL 编码（支持中文和特殊字符）
        encoded_query = quote_plus(query)
        template = self.SEARCH_ENGINES.get(engine, self.SEARCH_ENGINES["google"])
        url = template.format(query=encoded_query)

        await nav.goto(url)
        await asyncio.sleep(1.5)  # 等待搜索结果渲染

        text = await extract.get_text("body", max_length=8000)
        return f"搜索 [{engine}]: {query}\n\n{text}"

    async def search_and_open(
        self,
        query: str,
        result_index: int = 0,
        engine: str = "google",
    ) -> str:
        """
        搜索并打开第 N 个结果

        Args:
            query: 搜索关键词
            result_index: 要打开的结果索引（0 = 第一个结果，默认）
            engine: 搜索引擎

        Returns:
            str: 目标页面的主要内容
        """
        nav = BrowserNavigateTool()
        nav.set_session(await self._get_session())
        extract = BrowserExtractTool()
        extract.set_session(await self._get_session())

        await self.web_search(query, engine=engine)
        await asyncio.sleep(1.0)

        # 获取搜索结果链接（过滤搜索引擎自身链接）
        links = await extract.get_links("a[href]", max_count=50)
        engine_domains = {"google.com", "bing.com", "duckduckgo.com", "baidu.com"}
        valid_links = [
            lk for lk in links
            if lk["url"].startswith("http")
            and not any(d in lk["url"] for d in engine_domains)
            and len(lk["url"]) > 20  # 过滤过短的内部链接
        ]

        if not valid_links or result_index >= len(valid_links):
            return f"搜索 '{query}' 未找到有效结果链接（共 {len(valid_links)} 个候选）"

        target = valid_links[result_index]
        await nav.goto(target["url"])
        await asyncio.sleep(1.5)

        content = await extract.get_text("body", max_length=6000)
        title = await extract.get_title()
        current_url = await extract.get_current_url()

        return f"页面: {title}\nURL: {current_url}\n\n{content}"

    async def search_multiple(
        self,
        query: str,
        open_count: int = 3,
        engine: str = "google",
    ) -> str:
        """
        搜索并依次阅读前 N 个结果，汇总所有内容

        Args:
            query: 搜索关键词
            open_count: 打开结果数量（默认 3）
            engine: 搜索引擎

        Returns:
            str: 所有结果的聚合文本
        """
        results = []
        for i in range(open_count):
            try:
                content = await self.search_and_open(query, result_index=i, engine=engine)
                results.append(f"=== 结果 {i+1} ===\n{content}")
            except Exception as e:
                results.append(f"=== 结果 {i+1} 失败 ===\n{e}")

        return "\n\n".join(results)


# ─────────────────────────────────────────────
# 尝试注册到 MetaGPT 工具注册表
# ─────────────────────────────────────────────

def _try_register_tools() -> bool:
    """将浏览器工具注册到 MetaGPT 全局工具注册表，返回是否成功"""
    try:
        from metagpt.tools.tool_registry import register_tool  # type: ignore

        register_tool(tags=["browser", "navigate"])(BrowserNavigateTool)
        register_tool(tags=["browser", "interact"])(BrowserInteractTool)
        register_tool(tags=["browser", "extract"])(BrowserExtractTool)
        register_tool(tags=["browser", "search", "web"])(BrowserSearchTool)

        logger.info(
            "浏览器工具已注册到 MetaGPT 工具注册表: "
            "BrowserNavigateTool, BrowserInteractTool, BrowserExtractTool, BrowserSearchTool"
        )
        return True
    except ImportError:
        logger.debug("MetaGPT 未安装，跳过工具注册（直接使用时无需 MetaGPT）")
        return False
    except Exception as e:
        logger.warning(f"工具注册失败（不影响直接调用）: {e}")
        return False


# 模块导入时自动注册
_TOOLS_REGISTERED = _try_register_tools()
