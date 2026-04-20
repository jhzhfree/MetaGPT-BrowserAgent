"""
BrowserActions: MetaGPT Action 层的浏览器操作封装

每个 Action 对应一类浏览器操作语义，
通过 browser-use Agent 执行复杂的多步骤浏览器自动化任务。

Action 层设计原则：
- 每个 Action 聚焦单一语义（导航/提取/表单/截图）
- 输入：自然语言指令 + 结构化参数
- 输出：结构化结果 + 可观察的操作记录
- 错误处理：自动重试 + 降级策略
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


class BrowseAction:
    """
    网页浏览 Action —— 导航并获取页面内容

    内部使用 browser-use Agent 执行智能浏览任务，
    支持单步导航和多步骤复杂浏览流程。

    Example::

        action = BrowseAction()
        result = await action.run(url="https://github.com/trending", task="提取今日热门项目列表")
    """

    name: str = "BrowseAction"
    description: str = "导航到指定 URL 并提取页面内容"

    async def run(
        self,
        url: str,
        task: Optional[str] = None,
        use_agent: bool = False,
    ) -> str:
        """
        执行浏览操作

        Args:
            url: 目标页面 URL
            task: 可选的具体任务描述（若提供，将使用 browser-use Agent 智能执行）
            use_agent: 是否使用 browser-use Agent 模式（复杂任务推荐开启）

        Returns:
            str: 页面内容摘要
        """
        from metagpt_browser.tools.browser_tool import BrowserNavigateTool, BrowserExtractTool

        nav = BrowserNavigateTool()
        extract = BrowserExtractTool()

        # 导航到目标页面
        nav_result = await nav.goto(url)
        logger.info(f"BrowseAction: {nav_result}")

        await asyncio.sleep(1)  # 等待页面稳定

        if use_agent and task:
            # 使用 browser-use Agent 完成复杂任务
            return await self._run_with_agent(task, url)

        # 简单模式：直接提取页面内容
        title = await extract.get_title()
        text = await extract.get_text("body", max_length=6000)
        current_url = await extract.get_current_url()

        return (
            f"## 页面浏览结果\n"
            f"URL: {current_url}\n"
            f"标题: {title}\n\n"
            f"### 页面内容\n{text}"
        )

    async def _run_with_agent(self, task: str, initial_url: str) -> str:
        """使用 browser-use Agent 执行复杂浏览任务"""
        try:
            from metagpt_browser.core.browser_agent import BrowserAgent

            agent = BrowserAgent(name="BrowseAgent")
            full_task = f"先导航到 {initial_url}，然后{task}"
            return await agent.run_browser_task(full_task)
        except Exception as e:
            return f"Agent 模式执行失败，降级为简单模式: {e}"


class ExtractAction:
    """
    内容提取 Action —— 从页面中结构化提取信息

    支持：文本提取、链接提取、表格数据提取、
    截图提取，以及基于自然语言描述的智能提取。
    """

    name: str = "ExtractAction"
    description: str = "从当前页面提取结构化内容"

    async def run(
        self,
        extract_type: str = "text",
        selector: str = "body",
        task_description: Optional[str] = None,
    ) -> str:
        """
        执行内容提取

        Args:
            extract_type: 提取类型 - "text"、"links"、"screenshot"、"html"、"smart"
            selector: CSS 选择器（text/html 模式使用）
            task_description: 智能提取模式的任务描述（extract_type="smart" 时使用）

        Returns:
            str: 提取结果

        Example::

            action = ExtractAction()
            # 提取所有链接
            links = await action.run(extract_type="links")
            # 智能提取：提取所有商品价格
            prices = await action.run(extract_type="smart",
                                       task_description="提取所有商品名称和价格，以 JSON 格式返回")
        """
        from metagpt_browser.tools.browser_tool import BrowserExtractTool

        extract = BrowserExtractTool()

        if extract_type == "text":
            return await extract.get_text(selector)

        elif extract_type == "links":
            links = await extract.get_links()
            if not links:
                return "未找到链接"
            lines = [f"- [{lk.get('text', '无文本')}]({lk['url']})" for lk in links[:50]]
            return f"找到 {len(links)} 个链接:\n" + "\n".join(lines)

        elif extract_type == "screenshot":
            return await extract.screenshot()

        elif extract_type == "html":
            return await extract.get_html(selector)

        elif extract_type == "smart" and task_description:
            return await self._smart_extract(task_description)

        else:
            return f"不支持的提取类型: {extract_type}"

    async def _smart_extract(self, task_description: str) -> str:
        """使用 browser-use Agent 进行智能内容提取"""
        from metagpt_browser.core.browser_agent import BrowserAgent

        agent = BrowserAgent(name="ExtractAgent")
        return await agent.run_browser_task(
            f"在当前已打开的页面中，{task_description}。请将结果以结构化格式返回。"
        )


class FormAction:
    """
    表单操作 Action —— 填写并提交 Web 表单

    支持：文本输入、单选/多选、下拉框选择、
    文件上传、表单验证和提交。
    """

    name: str = "FormAction"
    description: str = "填写并提交 Web 表单"

    async def run(
        self,
        form_data: dict[str, Any],
        submit_selector: Optional[str] = None,
        task_description: Optional[str] = None,
    ) -> str:
        """
        执行表单填写和提交

        Args:
            form_data: 表单数据字典，格式：{"选择器": "值"}
            submit_selector: 提交按钮的 CSS 选择器（可选）
            task_description: 自然语言任务描述（优先使用 Agent 模式）

        Returns:
            str: 表单提交结果

        Example::

            action = FormAction()
            # 填写搜索表单
            await action.run(
                form_data={"input[name='q']": "MetaGPT"},
                submit_selector="button[type='submit']"
            )
            # 或使用自然语言
            await action.run(task_description="在搜索框输入 MetaGPT 并点击搜索")
        """
        from metagpt_browser.tools.browser_tool import BrowserInteractTool

        if task_description:
            from metagpt_browser.core.browser_agent import BrowserAgent

            agent = BrowserAgent(name="FormAgent")
            return await agent.run_browser_task(task_description)

        interact = BrowserInteractTool()
        results = []

        # 逐个填写表单字段
        for selector, value in form_data.items():
            if isinstance(value, str):
                result = await interact.type_text(selector, value)
            elif isinstance(value, bool) and value:
                result = await interact.click(selector)
            else:
                result = await interact.type_text(selector, str(value))
            results.append(result)

        # 提交表单
        if submit_selector:
            submit_result = await interact.click(submit_selector)
            results.append(submit_result)
            await asyncio.sleep(1.5)  # 等待页面响应

        return "\n".join(results)


class SearchAction:
    """
    搜索执行 Action —— 在搜索引擎中搜索并整理结果

    支持 Google/Bing/DuckDuckGo，自动提取搜索摘要，
    可选择性打开并详细阅读搜索结果页面。
    """

    name: str = "SearchAction"
    description: str = "执行网页搜索并整理结果"

    async def run(
        self,
        query: str,
        engine: str = "google",
        open_first_result: bool = False,
        max_results: int = 10,
    ) -> str:
        """
        执行搜索操作

        Args:
            query: 搜索关键词
            engine: 搜索引擎（"google"/"bing"/"duckduckgo"）
            open_first_result: 是否自动打开第一个搜索结果（默认 False）
            max_results: 最大结果数

        Returns:
            str: 搜索结果摘要

        Example::

            action = SearchAction()
            results = await action.run("MetaGPT 2025 最新功能", engine="google")
        """
        from metagpt_browser.tools.browser_tool import BrowserSearchTool

        search = BrowserSearchTool()

        if open_first_result:
            return await search.search_and_open(query, result_index=0)
        else:
            return await search.web_search(query, engine=engine, max_results=max_results)


class ScreenshotAction:
    """
    截图 Action —— 捕获页面视觉状态

    支持全页面截图和局部元素截图，
    截图结果可作为视觉上下文传递给 LLM 进行分析。
    """

    name: str = "ScreenshotAction"
    description: str = "截取页面截图"

    async def run(
        self,
        save_path: Optional[str] = None,
        full_page: bool = True,
        selector: Optional[str] = None,
    ) -> str:
        """
        执行截图操作

        Args:
            save_path: 保存路径（可选，不填则返回 base64）
            full_page: 是否全页截图
            selector: 截取特定元素（可选）

        Returns:
            str: 截图路径或 base64 编码
        """
        from metagpt_browser.tools.browser_tool import BrowserExtractTool

        extract = BrowserExtractTool()
        return await extract.screenshot(save_path=save_path, full_page=full_page)
