#!/usr/bin/env python3
"""
MetaGPT-BrowserAgent 快速开始示例

依赖安装：
    pip install browser-use playwright langchain-groq loguru rich python-dotenv
    playwright install chromium

环境配置（.env）：
    GROQ_API_KEY=your_key_here
    LLM_MODEL=llama-3.3-70b-versatile

运行：
    python examples/quick_start.py
"""

import asyncio
import os
import sys

# 确保项目路径在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from metagpt_browser import BrowserAgent


async def example_1_simple_task():
    """示例 1：简单任务 - 导航并提取内容"""
    print("\n" + "=" * 60)
    print("示例 1：导航并提取页面内容")
    print("=" * 60)

    async with BrowserAgent(name="QuickDemo", headless=True) as agent:
        result = await agent.run(
            "访问 https://example.com，告诉我页面标题和主要内容"
        )
        print(result)


async def example_2_search():
    """示例 2：搜索任务"""
    print("\n" + "=" * 60)
    print("示例 2：网页搜索")
    print("=" * 60)

    async with BrowserAgent(name="Searcher", headless=True) as agent:
        result = await agent.run(
            "在 Google 搜索 'Python 3.13 新特性'，返回前 5 个搜索结果的标题和链接"
        )
        print(result)


async def example_3_github_trending():
    """示例 3：GitHub trending"""
    print("\n" + "=" * 60)
    print("示例 3：GitHub Trending")
    print("=" * 60)

    async with BrowserAgent(name="GitHubScout", headless=True) as agent:
        result = await agent.run(
            "访问 https://github.com/trending，"
            "告诉我今天最热门的 5 个 Python 项目的名称、描述和 Star 数"
        )
        print(result)


async def example_4_with_config():
    """示例 4：使用自定义配置"""
    print("\n" + "=" * 60)
    print("示例 4：自定义 LLM 配置")
    print("=" * 60)

    # 直接在代码中传入 LLM 配置
    api_key = os.environ.get("GROQ_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")

    if not api_key:
        print("⚠️ 未设置 API Key，跳过 LLM 调用测试")
        print("请设置 GROQ_API_KEY 或 DEEPSEEK_API_KEY 环境变量")
        return

    agent = BrowserAgent(
        name="ConfiguredAgent",
        headless=True,
        max_browser_steps=10,
        task_timeout_seconds=120,
        llm_config={
            "provider": "groq",
            "model": "llama-3.3-70b-versatile",
            "api_key": api_key,
        },
    )

    async with agent:
        result = await agent.run(
            "访问 https://httpbin.org/html，告诉我页面内容"
        )
        print(result)


async def example_5_cli_role():
    """示例 5：使用 WebResearcher Role"""
    print("\n" + "=" * 60)
    print("示例 5：WebResearcher 角色")
    print("=" * 60)

    try:
        from metagpt_browser.roles.web_researcher import WebResearcher

        researcher = WebResearcher(headless=True)
        async with researcher:
            result = await researcher.research(
                topic="2025年 AI Agent 技术进展",
                auto_search=True,
            )
            print(result[:500] + "..." if len(result) > 500 else result)
    except Exception as e:
        print(f"WebResearcher 暂不可用: {e}")


async def example_6_browser_tools():
    """示例 6：直接使用浏览器工具（无需 AI）"""
    print("\n" + "=" * 60)
    print("示例 6：直接使用浏览器工具")
    print("=" * 60)

    from metagpt_browser.tools.browser_tool import (
        BrowserNavigateTool,
        BrowserExtractTool,
    )

    nav = BrowserNavigateTool()
    extract = BrowserExtractTool()

    # 直接导航
    await nav.goto("https://example.com")
    title = await extract.get_title()
    url = await extract.get_current_url()
    text = await extract.get_text("body", max_length=500)

    print(f"URL: {url}")
    print(f"标题: {title}")
    print(f"内容: {text[:300]}")
    print("✅ 无需 AI 的基础浏览器操作完成")


async def main():
    print("=" * 60)
    print("MetaGPT-BrowserAgent 快速开始")
    print("=" * 60)

    # 基础工具示例（无需 API Key）
    await example_6_browser_tools()

    # 带 AI 的示例（需要 API Key）
    api_key = os.environ.get("GROQ_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")

    if not api_key:
        print("\n⚠️  未设置 API Key，以下 AI 相关示例将被跳过")
        print("请先配置 .env 文件：")
        print("  cp .env.example .env")
        print("  # 编辑 .env，填入 GROQ_API_KEY")
        print("\nGroq 免费获取: https://console.groq.com/keys")
        return

    print(f"\n✅ 检测到 API Key，开始运行 AI 示例...")

    # 简单任务
    try:
        await example_1_simple_task()
    except Exception as e:
        print(f"示例 1 失败: {e}")

    # 搜索
    try:
        await example_2_search()
    except Exception as e:
        print(f"示例 2 失败: {e}")

    # GitHub trending
    try:
        await example_3_github_trending()
    except Exception as e:
        print(f"示例 3 失败: {e}")

    # 自定义配置
    try:
        await example_4_with_config()
    except Exception as e:
        print(f"示例 4 失败: {e}")

    # WebResearcher
    try:
        await example_5_cli_role()
    except Exception as e:
        print(f"示例 5 失败: {e}")

    print("\n" + "=" * 60)
    print("全部示例完成！")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
