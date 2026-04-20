"""
示例5：高级用法 - 直接使用 BrowserTool 底层工具

演示如何直接调用 BrowserTool 的底层 API 进行精细控制。
"""

import asyncio
from metagpt_browser.tools.browser_tool import (
    BrowserNavigateTool,
    BrowserInteractTool,
    BrowserExtractTool,
    BrowserSearchTool,
)
from metagpt_browser.actions.browser_actions import (
    BrowseAction,
    ExtractAction,
    FormAction,
    SearchAction,
    ScreenshotAction,
)


async def example_direct_tool_usage():
    """直接使用底层工具 API"""
    print("=" * 60)
    print("示例: 直接使用 BrowserTool 底层 API")
    print("=" * 60)

    nav = BrowserNavigateTool()
    interact = BrowserInteractTool()
    extract = BrowserExtractTool()
    search = BrowserSearchTool()

    # 导航
    print("1. 导航到 GitHub...")
    result = await nav.goto("https://github.com")
    print(result)

    # 搜索
    print("\n2. 在搜索框输入...")
    await interact.type_text("input[name='q']", "MetaGPT")
    await interact.press_key("Enter")
    await asyncio.sleep(1.5)

    # 提取结果
    print("\n3. 提取搜索结果...")
    title = await extract.get_title()
    print(f"页面标题: {title}")

    links = await extract.get_links("a.v-align-middle")
    print(f"找到 {len(links)} 个结果链接:")
    for lk in links[:5]:
        print(f"  - {lk.get('text', '')}: {lk['url']}")

    # 截图
    print("\n4. 截图...")
    screenshot_result = await extract.screenshot(save_path="/tmp/github_search.png")
    print(screenshot_result)


async def example_action_layer_usage():
    """使用 Action 层（更高级别封装）"""
    print("=" * 60)
    print("示例: 使用 Action 层")
    print("=" * 60)

    # 搜索 Action
    search_action = SearchAction()
    result = await search_action.run(
        query="browser-use Python automation 2025",
        engine="duckduckgo",
    )
    print("搜索结果预览:")
    print(result[:500])

    # 浏览 Action
    browse_action = BrowseAction()
    content = await browse_action.run(
        url="https://github.com/browser-use/browser-use",
    )
    print("\n仓库页面内容:")
    print(content[:800])

    # 提取 Action - 提取所有链接
    extract_action = ExtractAction()
    links = await extract_action.run(extract_type="links")
    print(f"\n页面链接摘要: {links[:300]}")


async def example_search_and_extract():
    """搜索并深度提取信息"""
    print("=" * 60)
    print("示例: 搜索 + 提取组合操作")
    print("=" * 60)

    search = BrowserSearchTool()

    # 搜索并打开第一个结果
    content = await search.search_and_open(
        query="MetaGPT browser automation tutorial",
        result_index=0,
    )
    print("第一个搜索结果内容:")
    print(content[:1000])


if __name__ == "__main__":
    asyncio.run(example_direct_tool_usage())
