"""
示例1：基础用法 - WebResearcher 研究任务

演示如何使用 WebResearcher 自主搜索和整理信息。
"""

import asyncio
import os
from metagpt_browser.roles.web_researcher import WebResearcher


async def example_basic_research():
    """基础研究任务示例"""
    print("=" * 60)
    print("示例: WebResearcher 基础研究任务")
    print("=" * 60)

    researcher = WebResearcher(
        name="研究员",
        headless=True,         # 无头模式（不显示浏览器窗口）
        max_browser_steps=15,  # 最多执行 15 步
    )

    # 方式1：指定 URL 进行深度研究
    result = await researcher.research(
        topic="MetaGPT 多智能体框架核心特性",
        sources=[
            "https://github.com/geekan/MetaGPT",
            "https://docs.deepwisdom.ai",
        ],
        focus_points=[
            "核心角色（PM/Architect/Engineer）",
            "Agent 间通信机制",
            "支持的 LLM 提供商",
            "Star 数量和社区活跃度",
        ],
    )
    print(result)

    await researcher.close()


async def example_auto_search_research():
    """自动搜索研究任务示例"""
    print("=" * 60)
    print("示例: 自动搜索研究")
    print("=" * 60)

    researcher = WebResearcher(headless=True)

    # 方式2：只给主题，自动搜索
    result = await researcher.run(
        "2025 年 AI Agent 框架对比：LangChain vs LlamaIndex vs MetaGPT vs CrewAI"
    )
    print(result)

    await researcher.close()


if __name__ == "__main__":
    # 需要设置 OPENAI_API_KEY 环境变量
    asyncio.run(example_basic_research())
