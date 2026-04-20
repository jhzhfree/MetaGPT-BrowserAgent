"""
WebTester: 自动化测试员角色

职责：
- 自主访问 Web 应用并验证功能正确性
- 生成测试用例并执行
- 记录测试结果和截图证据
- 生成测试报告

典型使用场景：
- 功能回归测试
- UI 冒烟测试
- 表单验证测试
- 多页面流程测试（注册→登录→操作）
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Optional

from metagpt_browser.core.browser_agent import BrowserAgent

logger = logging.getLogger(__name__)


@dataclass
class TestCase:
    """测试用例数据模型"""

    name: str
    description: str
    steps: list[str]
    expected_result: str
    status: str = "pending"  # pending / pass / fail / error
    actual_result: str = ""
    screenshot_path: Optional[str] = None
    error_message: str = ""


@dataclass
class TestReport:
    """测试报告数据模型"""

    target_url: str
    test_cases: list[TestCase] = field(default_factory=list)
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0

    def to_markdown(self) -> str:
        """生成 Markdown 格式测试报告"""
        self.total = len(self.test_cases)
        self.passed = sum(1 for tc in self.test_cases if tc.status == "pass")
        self.failed = sum(1 for tc in self.test_cases if tc.status == "fail")
        self.errors = sum(1 for tc in self.test_cases if tc.status == "error")

        pass_rate = (self.passed / self.total * 100) if self.total > 0 else 0

        lines = [
            f"# 自动化测试报告",
            f"",
            f"**目标应用**: {self.target_url}",
            f"**测试结果**: {self.passed}/{self.total} 通过（通过率 {pass_rate:.1f}%）",
            f"",
            f"| 状态 | 数量 |",
            f"|------|------|",
            f"| ✅ 通过 | {self.passed} |",
            f"| ❌ 失败 | {self.failed} |",
            f"| ⚠️ 错误 | {self.errors} |",
            f"",
            f"## 测试用例详情",
            f"",
        ]

        for tc in self.test_cases:
            icon = {"pass": "✅", "fail": "❌", "error": "⚠️", "pending": "⏳"}.get(tc.status, "❓")
            lines.append(f"### {icon} {tc.name}")
            lines.append(f"**描述**: {tc.description}")
            lines.append(f"**期望结果**: {tc.expected_result}")
            lines.append(f"**实际结果**: {tc.actual_result or '未执行'}")
            if tc.error_message:
                lines.append(f"**错误信息**: {tc.error_message}")
            if tc.screenshot_path:
                lines.append(f"**截图**: `{tc.screenshot_path}`")
            lines.append("")

        return "\n".join(lines)


class WebTester(BrowserAgent):
    """
    自动化测试员 —— 自主执行 Web 应用测试

    继承 BrowserAgent，通过自然语言描述测试用例，
    自动访问目标应用并验证功能。

    使用示例::

        tester = WebTester()
        report = await tester.test(
            url="https://example.com",
            test_cases=[
                "验证首页正常加载，标题包含 'Example'",
                "点击导航栏的 'About' 链接，验证跳转正确",
                "搜索 'Python'，验证出现搜索结果",
            ]
        )
        print(report.to_markdown())
    """

    def __init__(
        self,
        name: str = "WebTester",
        screenshot_on_fail: bool = True,
        screenshots_dir: str = "./test_screenshots",
        **kwargs,
    ):
        super().__init__(
            name=name,
            profile="WebTester",
            goal="自主测试 Web 应用功能，生成测试报告",
            **kwargs,
        )
        self.screenshot_on_fail = screenshot_on_fail
        self.screenshots_dir = screenshots_dir

    async def test(
        self,
        url: str,
        test_cases: list[str],
        context: Optional[str] = None,
    ) -> TestReport:
        """
        执行一组测试用例

        Args:
            url: 被测应用 URL
            test_cases: 测试用例描述列表（自然语言）
            context: 额外上下文（如登录凭据、测试环境说明）

        Returns:
            TestReport: 包含所有测试结果的报告对象
        """
        report = TestReport(target_url=url)
        logger.info(f"[{self.name}] 开始测试 {url}，共 {len(test_cases)} 个用例")

        for i, case_desc in enumerate(test_cases):
            tc = TestCase(
                name=f"TC-{i+1:03d}",
                description=case_desc,
                steps=[case_desc],
                expected_result="按描述验证通过",
            )

            try:
                result = await self._run_single_test(url, case_desc, context)
                tc.actual_result = result
                # 简单判断：结果中包含"失败"/"error"/"failed" 则标记为失败
                lower = result.lower()
                if any(kw in lower for kw in ["失败", "error", "failed", "not found", "timeout"]):
                    tc.status = "fail"
                    if self.screenshot_on_fail:
                        tc.screenshot_path = await self._take_screenshot(f"fail_tc{i+1:03d}")
                else:
                    tc.status = "pass"

            except Exception as e:
                tc.status = "error"
                tc.error_message = str(e)
                logger.error(f"[{self.name}] 测试用例 {tc.name} 执行异常: {e}")

            report.test_cases.append(tc)
            logger.info(
                f"[{self.name}] {tc.name}: {tc.status} - {case_desc[:50]}"
            )

        return report

    async def _run_single_test(
        self,
        url: str,
        case_desc: str,
        context: Optional[str],
    ) -> str:
        """执行单个测试用例"""
        context_str = f"\n\n额外信息：{context}" if context else ""
        task = (
            f"请测试以下功能：{case_desc}\n"
            f"目标应用：{url}\n"
            f"测试步骤：先导航到 {url}，然后按照测试描述执行操作，"
            f"最后验证结果并报告是否通过。{context_str}"
        )
        return await self.run_browser_task(task)

    async def _take_screenshot(self, prefix: str) -> str:
        """失败时自动截图"""
        import os

        os.makedirs(self.screenshots_dir, exist_ok=True)
        path = f"{self.screenshots_dir}/{prefix}.png"
        try:
            from metagpt_browser.tools.browser_tool import BrowserExtractTool

            extract = BrowserExtractTool()
            await extract.screenshot(save_path=path)
            return path
        except Exception:
            return ""

    async def quick_smoke_test(self, url: str) -> str:
        """
        快速冒烟测试：验证页面基本可访问性

        Args:
            url: 目标 URL

        Returns:
            str: 冒烟测试结果摘要
        """
        from metagpt_browser.tools.browser_tool import BrowserNavigateTool, BrowserExtractTool

        nav = BrowserNavigateTool()
        extract = BrowserExtractTool()

        await nav.goto(url)
        await asyncio.sleep(1)

        title = await extract.get_title()
        current_url = await extract.get_current_url()
        text_preview = await extract.get_text("body", max_length=500)

        return (
            f"## 冒烟测试结果\n"
            f"URL: {current_url}\n"
            f"标题: {title}\n"
            f"状态: {'✅ 页面正常加载' if title else '⚠️ 页面可能未正常加载'}\n\n"
            f"页面预览:\n{text_preview}"
        )

    async def run(self, instruction: str) -> str:
        """
        主入口：接收测试指令

        Args:
            instruction: 如 "测试 https://github.com 的搜索功能"
        """
        result = await self.run_browser_task(
            f"执行以下测试任务：{instruction}\n"
            f"请完成测试并报告结果（通过/失败/错误）。"
        )
        return result
