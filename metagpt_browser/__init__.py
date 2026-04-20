"""
MetaGPT-BrowserAgent: MetaGPT + browser-use 深度整合框架

让 MetaGPT 天生具备自主浏览器控制能力。

快速上手::

    from metagpt_browser import BrowserAgent, WebResearcher, WebScraper

    async with BrowserAgent() as agent:
        result = await agent.run("搜索 GitHub 上最新的 AI 项目")

    # 或使用专业角色
    researcher = WebResearcher()
    report = await researcher.research("大模型推理优化技术 2025")
"""

from __future__ import annotations

__version__ = "0.2.0"
__author__ = "MetaGPT-BrowserAgent Contributors"
__license__ = "MIT"

# 核心模块（必须导入，无外部依赖）
from metagpt_browser.core.browser_agent import BrowserAgent
from metagpt_browser.core.browser_context_manager import BrowserContextManager
from metagpt_browser.config import Settings

# 角色模块（无外部依赖）
from metagpt_browser.roles.web_researcher import WebResearcher
from metagpt_browser.roles.web_tester import WebTester, TestReport, TestCase
from metagpt_browser.roles.web_scraper import WebScraper
from metagpt_browser.roles.web_operator import WebOperator

# 工具模块（无外部依赖）
from metagpt_browser.tools.browser_tool import (
    BrowserNavigateTool,
    BrowserInteractTool,
    BrowserExtractTool,
    BrowserSearchTool,
)

# 技能模块
from metagpt_browser.skills import (
    GitHubSkills,
    SearchSkills,
    ScraperSkills,
    FormSkills,
    get_skill,
)

# 工具函数
from metagpt_browser.utils.page_parser import PageParser, ParsedPage
from metagpt_browser.utils.retry import async_retry, with_timeout, RateLimiter

__all__ = [
    # 核心
    "BrowserAgent",
    "BrowserContextManager",
    "Settings",
    # 角色
    "WebResearcher",
    "WebTester",
    "WebScraper",
    "WebOperator",
    # 数据模型
    "TestReport",
    "TestCase",
    # 工具
    "BrowserNavigateTool",
    "BrowserInteractTool",
    "BrowserExtractTool",
    "BrowserSearchTool",
    # 技能
    "GitHubSkills",
    "SearchSkills",
    "ScraperSkills",
    "FormSkills",
    "get_skill",
    # 工具函数
    "PageParser",
    "ParsedPage",
    "async_retry",
    "with_timeout",
    "RateLimiter",
    # 元信息
    "__version__",
]
