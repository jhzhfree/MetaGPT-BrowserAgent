"""
示例4：MetaGPT Team 协作模式

演示如何将 BrowserAgent 角色集成到 MetaGPT Team 中，
与其他角色协同完成复杂任务。

需要安装：pip install metagpt

任务场景：
- WebResearcher 负责调研竞品信息
- ProductManager 负责分析并生成需求文档
- 两者通过 MetaGPT 的消息总线协同工作
"""

import asyncio


async def example_team_collaboration():
    """MetaGPT Team 协作示例（需要 MetaGPT 安装）"""
    try:
        from metagpt.team import Team
        from metagpt.roles import ProductManager
    except ImportError:
        print("此示例需要安装 MetaGPT: pip install metagpt")
        print("当前演示模式：单独运行 WebResearcher")
        await _standalone_demo()
        return

    print("=" * 60)
    print("示例: MetaGPT Team 协作")
    print("=" * 60)

    from metagpt_browser.roles.web_researcher import WebResearcher

    # 组建 Team
    team = Team()
    team.hire([
        WebResearcher(name="研究员", headless=True),
        ProductManager(),  # MetaGPT 内置的产品经理角色
    ])

    # 启动协作任务
    team.invest(3.0)  # 预算（USD）
    await team.run(
        "调研 Notion、Obsidian、Roam Research 三款笔记工具的核心功能，"
        "分析各自优劣，并基于调研结果提出一个新笔记工具的产品需求文档"
    )


async def _standalone_demo():
    """单独运行 WebResearcher（不需要 MetaGPT Team）"""
    from metagpt_browser.roles.web_researcher import WebResearcher
    from metagpt_browser.roles.web_scraper import WebScraper

    print("=" * 60)
    print("独立演示：研究员 + 爬取员协同")
    print("=" * 60)

    researcher = WebResearcher(headless=True)
    scraper = WebScraper(headless=True)

    # Step 1: 研究员搜集概况
    print("\n[Step 1] 研究员开始搜集信息...")
    research_result = await researcher.research(
        topic="Python 异步编程最佳实践 2025",
        focus_points=["asyncio 新特性", "常见陷阱", "性能优化技巧"],
    )
    print(f"研究结果（前500字）:\n{research_result[:500]}...")

    # Step 2: 爬取员爬取具体数据
    print("\n[Step 2] 爬取员获取 GitHub 相关项目...")
    scrape_result = await scraper.scrape(
        url="https://github.com/search?q=python+asyncio&type=repositories&sort=stars",
        schema={"repo": "仓库名", "stars": "Star 数", "description": "描述"},
        max_items=10,
    )
    print(f"爬取结果:\n{scrape_result[:500]}...")

    await researcher.close()
    await scraper.close()

    print("\n✅ 演示完成")


if __name__ == "__main__":
    asyncio.run(example_team_collaboration())
