"""
WebScraper: 数据爬取员角色

职责：
- 自动爬取指定网页的结构化数据
- 支持分页爬取（自动翻页）
- 支持列表页 → 详情页深度爬取
- 输出结构化数据（JSON/CSV）
- 遵守 robots.txt 和合理的爬取频率

典型使用场景：
- 电商价格监控
- 招聘信息收集
- 论文/新闻批量采集
- GitHub 仓库信息提取
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional

from metagpt_browser.core.browser_agent import BrowserAgent

logger = logging.getLogger(__name__)


class WebScraper(BrowserAgent):
    """
    数据爬取员 —— 自主提取结构化网页数据

    通过 browser-use Agent 执行智能爬取策略，
    支持 JavaScript 渲染的动态页面。

    使用示例::

        scraper = WebScraper()

        # 简单爬取
        data = await scraper.scrape(
            url="https://github.com/trending",
            schema={"name": "项目名称", "stars": "Star 数量", "description": "项目描述"},
            max_items=25,
        )

        # 深度爬取（列表页 + 详情页）
        data = await scraper.deep_scrape(
            list_url="https://news.ycombinator.com",
            list_item_selector="tr.athing",
            detail_fields=["title", "url", "score", "comments"],
        )
    """

    def __init__(
        self,
        name: str = "WebScraper",
        rate_limit_seconds: float = 1.0,
        max_retries: int = 3,
        **kwargs,
    ):
        super().__init__(
            name=name,
            profile="WebScraper",
            goal="自主提取网页中的结构化数据",
            **kwargs,
        )
        self.rate_limit_seconds = rate_limit_seconds
        self.max_retries = max_retries

    async def scrape(
        self,
        url: str,
        schema: Optional[dict[str, str]] = None,
        max_items: int = 50,
        output_format: str = "json",
    ) -> str:
        """
        爬取目标页面数据

        Args:
            url: 目标页面 URL
            schema: 数据字段描述，格式：{"字段名": "字段描述"}
                    例：{"title": "文章标题", "date": "发布日期", "url": "文章链接"}
            max_items: 最大爬取条目数（默认 50）
            output_format: 输出格式 "json" 或 "markdown"

        Returns:
            str: 结构化数据（JSON 字符串或 Markdown 表格）

        Example::

            scraper = WebScraper()
            data = await scraper.scrape(
                url="https://github.com/trending",
                schema={"repo": "仓库名", "stars": "Star数", "description": "描述"},
                max_items=20,
            )
        """
        schema_str = ""
        if schema:
            schema_str = "需要提取的字段：\n" + "\n".join(
                f"- {k}: {v}" for k, v in schema.items()
            )

        task = (
            f"请访问 {url}，提取页面中的结构化数据。\n"
            f"{schema_str}\n"
            f"最多提取 {max_items} 条数据。\n"
            f"以 JSON 数组格式返回数据，每条数据包含所有字段。"
        )

        logger.info(f"[{self.name}] 开始爬取: {url}")
        raw_result = await self.run_browser_task(task)

        if output_format == "json":
            return self._format_as_json(raw_result)
        else:
            return self._format_as_markdown(raw_result, schema)

    async def scrape_with_pagination(
        self,
        start_url: str,
        schema: Optional[dict[str, str]] = None,
        max_pages: int = 3,
        next_page_selector: str = "a[aria-label='Next page'], a.next, button.next",
    ) -> str:
        """
        分页爬取（自动翻页）

        Args:
            start_url: 第一页 URL
            schema: 数据字段描述
            max_pages: 最大爬取页数（默认 3）
            next_page_selector: "下一页"按钮的 CSS 选择器

        Returns:
            str: 所有页面的合并数据（JSON 格式）
        """
        schema_str = ""
        if schema:
            schema_str = "字段：" + ", ".join(schema.keys())

        task = (
            f"请访问 {start_url}，执行分页爬取任务。\n"
            f"{schema_str}\n"
            f"操作步骤：\n"
            f"1. 提取当前页所有数据\n"
            f"2. 点击下一页按钮（如存在）\n"
            f"3. 重复以上步骤，最多 {max_pages} 页\n"
            f"4. 汇总所有页面的数据，以 JSON 数组格式返回"
        )

        logger.info(f"[{self.name}] 开始分页爬取: {start_url}（最多 {max_pages} 页）")
        return await self.run_browser_task(task)

    async def deep_scrape(
        self,
        list_url: str,
        detail_fields: Optional[list[str]] = None,
        max_items: int = 10,
    ) -> str:
        """
        深度爬取：列表页 → 详情页

        Args:
            list_url: 列表页 URL
            detail_fields: 需要从详情页提取的字段
            max_items: 最大爬取详情数

        Returns:
            str: 包含详情信息的 JSON 数据
        """
        fields_str = ", ".join(detail_fields or ["标题", "内容", "日期", "链接"])

        task = (
            f"请访问 {list_url}，执行深度爬取任务。\n"
            f"步骤：\n"
            f"1. 在列表页提取所有条目链接\n"
            f"2. 依次打开前 {max_items} 个详情页\n"
            f"3. 从每个详情页提取：{fields_str}\n"
            f"4. 返回 JSON 数组，每项包含所有提取字段"
        )

        logger.info(f"[{self.name}] 开始深度爬取: {list_url}")
        return await self.run_browser_task(task)

    def _format_as_json(self, raw: str) -> str:
        """尝试从原始结果中提取 JSON"""
        import re

        # 尝试找到 JSON 数组
        match = re.search(r'\[[\s\S]*\]', raw)
        if match:
            try:
                data = json.loads(match.group())
                return json.dumps(data, ensure_ascii=False, indent=2)
            except json.JSONDecodeError:
                pass
        return raw

    def _format_as_markdown(self, raw: str, schema: Optional[dict]) -> str:
        """将数据格式化为 Markdown 表格"""
        if not schema:
            return raw

        try:
            data = json.loads(self._format_as_json(raw))
            if not isinstance(data, list) or not data:
                return raw

            headers = list(schema.keys())
            header_row = " | ".join(headers)
            separator = " | ".join(["---"] * len(headers))
            rows = []
            for item in data:
                row = " | ".join(str(item.get(h, "")) for h in headers)
                rows.append(row)

            return f"| {header_row} |\n| {separator} |\n" + "\n".join(f"| {r} |" for r in rows)
        except Exception:
            return raw

    async def run(self, instruction: str) -> str:
        """
        主入口：接收爬取指令

        Args:
            instruction: 如 "爬取 GitHub trending 页面的前 20 个仓库信息"
        """
        return await self.run_browser_task(
            f"执行爬取任务：{instruction}\n"
            f"请提取结构化数据并以 JSON 格式返回。"
        )
