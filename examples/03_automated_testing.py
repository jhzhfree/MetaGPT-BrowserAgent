"""
示例3：WebTester 自动化测试

演示如何使用 WebTester 对 Web 应用进行自动化功能测试。
"""

import asyncio
from metagpt_browser.roles.web_tester import WebTester


async def example_smoke_test():
    """冒烟测试示例"""
    print("=" * 60)
    print("示例: 网站冒烟测试")
    print("=" * 60)

    tester = WebTester(
        headless=True,
        screenshot_on_fail=True,
        screenshots_dir="./test_results/screenshots",
    )

    # 快速冒烟测试
    result = await tester.quick_smoke_test("https://github.com")
    print(result)

    await tester.close()


async def example_functional_test():
    """功能测试示例"""
    print("=" * 60)
    print("示例: GitHub 功能测试")
    print("=" * 60)

    tester = WebTester(headless=True, screenshot_on_fail=True)

    # 定义测试用例（自然语言）
    test_cases = [
        "验证 GitHub 首页能正常加载，页面标题包含 'GitHub'",
        "在搜索框输入 'MetaGPT' 并按回车，验证出现搜索结果",
        "点击第一个搜索结果，验证能进入该仓库页面",
        "验证仓库页面包含 'Star' 按钮",
        "验证页面响应时间在 5 秒内",
    ]

    report = await tester.test(
        url="https://github.com",
        test_cases=test_cases,
        context="这是 GitHub 官网，无需登录即可访问",
    )

    print(report.to_markdown())

    await tester.close()


async def example_form_test():
    """表单测试示例"""
    print("=" * 60)
    print("示例: 表单验证测试")
    print("=" * 60)

    tester = WebTester(headless=True)

    test_cases = [
        "验证搜索表单可以正常提交",
        "在搜索框输入特殊字符 '<script>' 验证没有 XSS 漏洞",
        "验证空输入提交时有错误提示",
    ]

    report = await tester.test(
        url="https://duckduckgo.com",
        test_cases=test_cases,
    )

    print(report.to_markdown())
    await tester.close()


if __name__ == "__main__":
    asyncio.run(example_functional_test())
