"""
示例2：WebScraper 数据爬取

演示从 GitHub Trending 页面爬取热门项目数据。
"""

import asyncio
import json
from metagpt_browser.roles.web_scraper import WebScraper


async def example_github_trending_scrape():
    """爬取 GitHub Trending 数据"""
    print("=" * 60)
    print("示例: 爬取 GitHub Trending 热门项目")
    print("=" * 60)

    scraper = WebScraper(
        name="DataScraper",
        headless=True,
        rate_limit_seconds=1.0,
    )

    # 爬取 GitHub Trending
    result = await scraper.scrape(
        url="https://github.com/trending",
        schema={
            "repo": "仓库名（格式：owner/repo）",
            "stars": "Star 数量",
            "description": "仓库描述",
            "language": "主要编程语言",
            "stars_today": "今日新增 Star",
        },
        max_items=25,
        output_format="json",
    )

    print("爬取结果:")
    print(result)

    await scraper.close()


async def example_hacker_news_scrape():
    """爬取 Hacker News 热门新闻"""
    print("=" * 60)
    print("示例: 爬取 Hacker News 头版")
    print("=" * 60)

    scraper = WebScraper(headless=True)

    result = await scraper.scrape(
        url="https://news.ycombinator.com",
        schema={
            "title": "新闻标题",
            "url": "原文链接",
            "score": "得分",
            "comments": "评论数",
        },
        max_items=30,
        output_format="markdown",
    )

    print(result)
    await scraper.close()


async def example_pagination_scrape():
    """分页爬取示例"""
    print("=" * 60)
    print("示例: 分页爬取 GitHub Issues")
    print("=" * 60)

    scraper = WebScraper(headless=True)

    result = await scraper.scrape_with_pagination(
        start_url="https://github.com/geekan/MetaGPT/issues",
        schema={"title": "Issue 标题", "labels": "标签", "date": "日期"},
        max_pages=2,
    )

    print(result)
    await scraper.close()


if __name__ == "__main__":
    asyncio.run(example_github_trending_scrape())
