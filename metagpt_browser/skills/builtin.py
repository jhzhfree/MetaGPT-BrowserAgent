"""
预置技能库 —— 常用网页操作技能集合

每个技能是一个高层封装，将多步骤操作组合为一个可复用的方法。
用户可以直接调用技能，无需关心底层浏览器操作细节。

技能分类：
- GitHubSkills   - GitHub 仓库操作（搜索、获取信息、Issue 管理）
- SearchSkills   - 多引擎搜索与内容聚合
- ScraperSkills  - 常用网站数据提取（新闻、招聘、电商）
- FormSkills     - 常见表单填写模式
- MonitorSkills  - 网页内容监控

使用方式::

    from metagpt_browser.skills import GitHubSkills

    skills = GitHubSkills(agent)
    repo_info = await skills.get_repo_info("geekan/MetaGPT")
    trending = await skills.get_trending(language="python", period="daily")
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, Optional

logger = logging.getLogger(__name__)


class BaseSkill:
    """技能基类，持有 BrowserAgent 引用"""

    def __init__(self, agent=None):
        """
        Args:
            agent: BrowserAgent 实例（可选，不填时创建临时实例）
        """
        self._agent = agent

    async def _run(self, task: str) -> str:
        """通过 Agent 执行任务"""
        if self._agent is None:
            from metagpt_browser.core.browser_agent import BrowserAgent
            async with BrowserAgent(name=self.__class__.__name__) as agent:
                return await agent.run_browser_task(task)
        return await self._agent.run_browser_task(task)

    async def _navigate(self, url: str) -> str:
        """直接导航（不经过 Agent，更快）"""
        from metagpt_browser.tools.browser_tool import BrowserNavigateTool
        nav = BrowserNavigateTool()
        return await nav.goto(url)

    async def _extract_text(self, selector: str = "body", max_length: int = 8000) -> str:
        """直接提取文本"""
        from metagpt_browser.tools.browser_tool import BrowserExtractTool
        extract = BrowserExtractTool()
        return await extract.get_text(selector, max_length)


class GitHubSkills(BaseSkill):
    """
    GitHub 操作技能集

    Example::

        from metagpt_browser.skills import GitHubSkills
        skills = GitHubSkills()
        info = await skills.get_repo_info("geekan/MetaGPT")
        trending = await skills.get_trending(language="python")
    """

    async def get_repo_info(self, repo: str) -> dict:
        """
        获取仓库基本信息

        Args:
            repo: 仓库名（格式 owner/repo）

        Returns:
            dict: {name, description, stars, forks, language, topics, url}
        """
        task = (
            f"访问 https://github.com/{repo}，提取以下仓库信息：\n"
            f"1. 仓库名称和描述\n"
            f"2. Star 数量、Fork 数量\n"
            f"3. 主要编程语言\n"
            f"4. Topics/标签\n"
            f"5. 最近更新时间\n"
            f"以 JSON 格式返回所有字段。"
        )
        result = await self._run(task)
        return self._try_parse_json(result, {
            "name": repo,
            "url": f"https://github.com/{repo}",
            "raw": result,
        })

    async def get_trending(
        self,
        language: str = "",
        period: str = "daily",
        limit: int = 25,
    ) -> list[dict]:
        """
        获取 GitHub 热门仓库

        Args:
            language: 编程语言过滤（可选，如 "python"、"javascript"）
            period: 时间范围，"daily"、"weekly"、"monthly"
            limit: 最大返回数量

        Returns:
            list[dict]: 仓库列表，每项包含 name/description/stars/language
        """
        url = "https://github.com/trending"
        if language:
            url += f"/{language.lower()}"
        url += f"?since={period}"

        task = (
            f"访问 {url}，提取 GitHub Trending 页面的热门仓库列表。\n"
            f"对每个仓库提取：名称（owner/repo格式）、描述、Star 数量、编程语言、今日新增 Star 数。\n"
            f"最多提取 {limit} 个仓库。\n"
            f"以 JSON 数组格式返回。"
        )
        result = await self._run(task)
        parsed = self._try_parse_json(result, [])
        return parsed if isinstance(parsed, list) else []

    async def search_repos(
        self,
        query: str,
        sort: str = "stars",
        limit: int = 10,
    ) -> list[dict]:
        """
        搜索 GitHub 仓库

        Args:
            query: 搜索关键词
            sort: 排序方式，"stars"、"forks"、"updated"
            limit: 最大返回数量

        Returns:
            list[dict]: 搜索结果列表
        """
        from urllib.parse import quote_plus
        encoded = quote_plus(query)
        url = f"https://github.com/search?q={encoded}&type=repositories&s={sort}"

        task = (
            f"访问 {url}，提取搜索结果中的前 {limit} 个仓库信息：\n"
            f"- 仓库名称（owner/repo 格式）\n"
            f"- 描述\n"
            f"- Star 数量\n"
            f"- 主要编程语言\n"
            f"以 JSON 数组格式返回。"
        )
        result = await self._run(task)
        parsed = self._try_parse_json(result, [])
        return parsed if isinstance(parsed, list) else []

    async def get_readme(self, repo: str, max_length: int = 5000) -> str:
        """
        获取仓库 README 内容

        Args:
            repo: 仓库名（格式 owner/repo）
            max_length: 最大字符数

        Returns:
            str: README 内容（Markdown 格式）
        """
        task = (
            f"访问 https://github.com/{repo}，提取 README 的完整内容。\n"
            f"只返回 README 正文内容（Markdown 格式），最多 {max_length} 字符。"
        )
        return await self._run(task)

    async def get_issues(
        self,
        repo: str,
        state: str = "open",
        limit: int = 20,
    ) -> list[dict]:
        """
        获取仓库 Issues 列表

        Args:
            repo: 仓库名
            state: "open" 或 "closed"
            limit: 最大数量

        Returns:
            list[dict]: Issues 列表
        """
        url = f"https://github.com/{repo}/issues?state={state}"
        task = (
            f"访问 {url}，提取前 {limit} 个 Issues 的信息：\n"
            f"- Issue 编号\n"
            f"- 标题\n"
            f"- 标签\n"
            f"- 创建时间\n"
            f"- 评论数\n"
            f"以 JSON 数组格式返回。"
        )
        result = await self._run(task)
        parsed = self._try_parse_json(result, [])
        return parsed if isinstance(parsed, list) else []

    @staticmethod
    def _try_parse_json(text: str, default: Any) -> Any:
        """从文本中提取 JSON 数据"""
        # 先尝试直接解析
        try:
            return json.loads(text)
        except Exception:
            pass
        # 尝试提取 JSON 块
        for pattern in (r'\[[\s\S]*\]', r'\{[\s\S]*\}'):
            match = re.search(pattern, text)
            if match:
                try:
                    return json.loads(match.group())
                except Exception:
                    pass
        return default


class SearchSkills(BaseSkill):
    """
    搜索与内容聚合技能集

    Example::

        skills = SearchSkills()
        summary = await skills.research_topic("MetaGPT vs AutoGPT 对比")
    """

    async def research_topic(
        self,
        topic: str,
        sources: int = 3,
        engine: str = "google",
    ) -> str:
        """
        研究某个话题，自动搜索并聚合多个来源

        Args:
            topic: 研究主题
            sources: 阅读来源数量（默认 3）
            engine: 搜索引擎

        Returns:
            str: 聚合研究摘要
        """
        task = (
            f"请深入研究主题：{topic}\n\n"
            f"步骤：\n"
            f"1. 使用 {engine} 搜索：{topic}\n"
            f"2. 打开前 {sources} 个最相关的结果\n"
            f"3. 从每个页面提取核心观点和关键数据\n"
            f"4. 整合所有信息，生成一份全面的研究摘要\n\n"
            f"最终输出格式：\n"
            f"- 核心结论（3-5 条）\n"
            f"- 详细分析\n"
            f"- 信息来源列表"
        )
        return await self._run(task)

    async def compare_topics(self, topics: list[str]) -> str:
        """
        对比多个主题

        Args:
            topics: 要对比的主题列表

        Returns:
            str: 对比分析报告
        """
        topics_str = " vs ".join(topics)
        task = (
            f"请对比分析以下主题：{topics_str}\n\n"
            f"对每个主题分别搜索并提取信息，然后从以下维度进行对比：\n"
            f"- 核心功能/特性\n"
            f"- 优缺点\n"
            f"- 适用场景\n"
            f"- 社区活跃度\n"
            f"输出格式：Markdown 对比表格 + 总结建议。"
        )
        return await self._run(task)

    async def monitor_keyword(
        self,
        keyword: str,
        engine: str = "google",
        news_only: bool = True,
    ) -> list[dict]:
        """
        监控关键词最新动态

        Args:
            keyword: 监控关键词
            engine: 搜索引擎
            news_only: 是否只看新闻

        Returns:
            list[dict]: 最新相关信息列表
        """
        if news_only:
            from urllib.parse import quote_plus
            url = f"https://news.google.com/search?q={quote_plus(keyword)}&hl=zh-CN"
            task = (
                f"访问 {url}，提取关于「{keyword}」的最新新闻。\n"
                f"对每条新闻提取：标题、来源、发布时间、摘要、链接。\n"
                f"以 JSON 数组格式返回前 20 条。"
            )
        else:
            task = (
                f"搜索「{keyword}」的最新动态，关注过去 7 天内的内容。\n"
                f"整理出最重要的 10 条更新，包含标题、来源、时间、摘要。\n"
                f"以 JSON 数组格式返回。"
            )
        result = await self._run(task)
        parsed = GitHubSkills._try_parse_json(result, [])
        return parsed if isinstance(parsed, list) else [{"summary": result}]


class ScraperSkills(BaseSkill):
    """
    常用网站数据提取技能

    Example::

        skills = ScraperSkills()
        jobs = await skills.scrape_jobs("Python 工程师", city="北京")
    """

    async def scrape_hacker_news(self, limit: int = 30) -> list[dict]:
        """获取 Hacker News 热门文章"""
        task = (
            f"访问 https://news.ycombinator.com，提取前 {limit} 条新闻。\n"
            f"对每条提取：排名、标题、URL、积分、评论数、发布时间。\n"
            f"以 JSON 数组格式返回。"
        )
        result = await self._run(task)
        parsed = GitHubSkills._try_parse_json(result, [])
        return parsed if isinstance(parsed, list) else []

    async def scrape_product_hunt(self, limit: int = 20) -> list[dict]:
        """获取 Product Hunt 今日热门产品"""
        task = (
            f"访问 https://www.producthunt.com，提取今日热门产品前 {limit} 个。\n"
            f"对每个产品提取：名称、描述、标签、投票数、链接。\n"
            f"以 JSON 数组格式返回。"
        )
        result = await self._run(task)
        parsed = GitHubSkills._try_parse_json(result, [])
        return parsed if isinstance(parsed, list) else []

    async def scrape_arxiv(
        self,
        query: str,
        limit: int = 10,
        category: str = "cs.AI",
    ) -> list[dict]:
        """
        搜索 arXiv 论文

        Args:
            query: 搜索关键词
            limit: 最大数量
            category: arXiv 分类（如 cs.AI, cs.LG, cs.CL）

        Returns:
            list[dict]: 论文列表
        """
        from urllib.parse import quote_plus
        encoded = quote_plus(query)
        url = f"https://arxiv.org/search/?query={encoded}&searchtype=all&start=0"
        if category:
            url += f"&category={category}"

        task = (
            f"访问 {url}，提取前 {limit} 篇论文信息：\n"
            f"- 标题\n"
            f"- 作者\n"
            f"- 发布日期\n"
            f"- 摘要（前 300 字）\n"
            f"- arXiv 链接\n"
            f"以 JSON 数组格式返回。"
        )
        result = await self._run(task)
        parsed = GitHubSkills._try_parse_json(result, [])
        return parsed if isinstance(parsed, list) else []

    async def scrape_jobs(
        self,
        keyword: str,
        site: str = "boss",
        limit: int = 20,
    ) -> list[dict]:
        """
        搜索招聘信息

        Args:
            keyword: 职位关键词
            site: 招聘网站，"boss"（BOSS直聘）或 "lagou"（拉勾）
            limit: 最大数量

        Returns:
            list[dict]: 招聘信息列表
        """
        from urllib.parse import quote_plus
        encoded = quote_plus(keyword)

        if site == "boss":
            url = f"https://www.zhipin.com/web/geek/job?query={encoded}"
        else:
            url = f"https://www.lagou.com/wn/jobs?kd={encoded}"

        task = (
            f"访问 {url}，提取招聘信息前 {limit} 条：\n"
            f"- 职位名称\n"
            f"- 公司名称\n"
            f"- 薪资范围\n"
            f"- 工作地点\n"
            f"- 经验要求\n"
            f"以 JSON 数组格式返回。"
        )
        result = await self._run(task)
        parsed = GitHubSkills._try_parse_json(result, [])
        return parsed if isinstance(parsed, list) else []


class FormSkills(BaseSkill):
    """
    表单操作技能集

    封装常见的 Web 表单填写模式。

    Example::

        skills = FormSkills()
        await skills.login(url, username, password)
    """

    async def login(
        self,
        url: str,
        username: str,
        password: str,
        username_selector: str = "input[type='email'], input[name='username'], input[name='email'], #username",
        password_selector: str = "input[type='password'], #password",
        submit_selector: str = "button[type='submit'], input[type='submit']",
    ) -> str:
        """
        通用登录表单填写

        Args:
            url: 登录页面 URL
            username: 用户名或邮箱
            password: 密码
            username_selector: 用户名输入框选择器（逗号分隔的备选）
            password_selector: 密码输入框选择器
            submit_selector: 提交按钮选择器

        Returns:
            str: 登录结果描述
        """
        task = (
            f"访问 {url}，填写登录表单：\n"
            f"- 在用户名/邮箱输入框中填入：{username}\n"
            f"- 在密码输入框中填入：{password}\n"
            f"- 点击登录/提交按钮\n"
            f"- 等待页面跳转，报告是否登录成功（根据页面变化判断）"
        )
        return await self._run(task)

    async def fill_contact_form(
        self,
        url: str,
        name: str,
        email: str,
        message: str,
        extra_fields: Optional[dict] = None,
    ) -> str:
        """
        填写联系/咨询表单

        Args:
            url: 表单页面 URL
            name: 姓名
            email: 邮箱
            message: 消息内容
            extra_fields: 额外字段 {"字段描述": "值"}

        Returns:
            str: 提交结果
        """
        extra_str = ""
        if extra_fields:
            extra_str = "\n".join(f"- 在{k}中填入：{v}" for k, v in extra_fields.items())
            extra_str = f"\n额外字段：\n{extra_str}"

        task = (
            f"访问 {url}，填写联系表单：\n"
            f"- 姓名：{name}\n"
            f"- 邮箱：{email}\n"
            f"- 消息：{message}"
            f"{extra_str}\n"
            f"- 点击提交按钮\n"
            f"- 报告提交结果"
        )
        return await self._run(task)


# 技能注册表
SKILL_REGISTRY = {
    "github": GitHubSkills,
    "search": SearchSkills,
    "scraper": ScraperSkills,
    "form": FormSkills,
}


def get_skill(name: str, agent=None):
    """
    获取技能实例

    Args:
        name: 技能名称，"github"、"search"、"scraper"、"form"
        agent: BrowserAgent 实例（可选）

    Returns:
        BaseSkill 子类实例

    Example::

        from metagpt_browser.skills import get_skill
        github = get_skill("github")
        trending = await github.get_trending()
    """
    cls = SKILL_REGISTRY.get(name)
    if cls is None:
        available = ", ".join(SKILL_REGISTRY.keys())
        raise ValueError(f"未知技能: {name}。可用技能: {available}")
    return cls(agent)
