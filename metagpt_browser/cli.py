"""
MetaGPT-BrowserAgent CLI 入口

支持从命令行直接运行 BrowserAgent 任务：

    # 研究任务
    mgpt-browser research "MetaGPT 的核心架构和最新特性"

    # 爬取任务
    mgpt-browser scrape https://github.com/trending --fields "name,stars,description"

    # 测试任务
    mgpt-browser test https://github.com --cases "验证首页加载,测试搜索功能"

    # 操作任务
    mgpt-browser operate "在 Google 搜索 Python 3.13 新特性并整理成报告"
"""

from __future__ import annotations

import argparse
import asyncio
import sys


async def _run_research(args):
    from metagpt_browser.roles.web_researcher import WebResearcher

    researcher = WebResearcher(headless=not args.show_browser)
    result = await researcher.research(
        topic=args.topic,
        auto_search=True,
    )
    print(result)


async def _run_scrape(args):
    from metagpt_browser.roles.web_scraper import WebScraper

    scraper = WebScraper(headless=not args.show_browser)
    schema = None
    if args.fields:
        schema = {f.strip(): f.strip() for f in args.fields.split(",")}
    result = await scraper.scrape(
        url=args.url,
        schema=schema,
        max_items=args.max_items,
    )
    print(result)


async def _run_test(args):
    from metagpt_browser.roles.web_tester import WebTester

    tester = WebTester(headless=not args.show_browser)
    cases = [c.strip() for c in args.cases.split(",")]
    report = await tester.test(url=args.url, test_cases=cases)
    print(report.to_markdown())


async def _run_operate(args):
    from metagpt_browser.roles.web_operator import WebOperator

    operator = WebOperator(headless=not args.show_browser)
    result = await operator.run(args.instruction)
    print(result)


def main():
    parser = argparse.ArgumentParser(
        prog="mgpt-browser",
        description="MetaGPT-BrowserAgent CLI —— 让 MetaGPT 控制浏览器",
    )
    parser.add_argument(
        "--show-browser",
        action="store_true",
        help="显示浏览器窗口（默认无头模式）",
    )

    subparsers = parser.add_subparsers(dest="command", help="操作类型")

    # research 子命令
    research_parser = subparsers.add_parser("research", help="网页研究任务")
    research_parser.add_argument("topic", help="研究主题")

    # scrape 子命令
    scrape_parser = subparsers.add_parser("scrape", help="数据爬取任务")
    scrape_parser.add_argument("url", help="目标 URL")
    scrape_parser.add_argument("--fields", help="提取字段（逗号分隔）")
    scrape_parser.add_argument("--max-items", type=int, default=50, help="最大条目数")

    # test 子命令
    test_parser = subparsers.add_parser("test", help="自动化测试任务")
    test_parser.add_argument("url", help="目标应用 URL")
    test_parser.add_argument("--cases", required=True, help="测试用例（逗号分隔）")

    # operate 子命令
    operate_parser = subparsers.add_parser("operate", help="网页操作任务")
    operate_parser.add_argument("instruction", help="操作指令（自然语言）")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    command_map = {
        "research": _run_research,
        "scrape": _run_scrape,
        "test": _run_test,
        "operate": _run_operate,
    }

    handler = command_map.get(args.command)
    if handler:
        asyncio.run(handler(args))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
