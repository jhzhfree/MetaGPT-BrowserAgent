"""
WebOperator: 网页操作员角色

职责：
- 执行复杂的多步骤网页操作流程
- 自动化 SaaS 工具操作（GitHub、Jira、Notion 等）
- 表单填写、数据录入自动化
- 网页应用批量操作

典型使用场景：
- 自动提交 GitHub Issue
- 自动填写招聘网站申请表
- 批量修改 Notion 数据库
- 自动化工作流（审批、通知、更新）
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

from metagpt_browser.core.browser_agent import BrowserAgent

logger = logging.getLogger(__name__)


class WebOperator(BrowserAgent):
    """
    网页操作员 —— 执行复杂多步骤网页操作

    继承 BrowserAgent，通过 browser-use Agent 的智能规划能力，
    自动将高层操作指令分解为具体的浏览器操作序列。

    使用示例::

        operator = WebOperator()

        # GitHub 操作
        await operator.operate_github(
            repo="geekan/MetaGPT",
            action="create_issue",
            data={"title": "Bug: xxx", "body": "...", "labels": ["bug"]}
        )

        # 通用操作
        result = await operator.run(
            "在 GitHub 上 Star MetaGPT 仓库，然后提交一个 Issue 询问 API 文档"
        )
    """

    # 预置操作模板
    OPERATION_TEMPLATES = {
        "github_create_issue": (
            "访问 https://github.com/{repo}/issues/new，"
            "填写标题：{title}，"
            "填写描述：{body}，"
            "然后提交 Issue。"
        ),
        "github_star": "访问 https://github.com/{repo}，点击 Star 按钮。",
        "search_google": "在 Google 搜索：{query}，返回前 {max_results} 个结果。",
        "fill_form": "访问 {url}，填写表单数据：{form_data}，然后提交。",
        "download_file": "访问 {url}，找到并下载文件：{filename}。",
    }

    def __init__(
        self,
        name: str = "WebOperator",
        max_operation_steps: int = 30,
        confirm_before_submit: bool = False,
        **kwargs,
    ):
        super().__init__(
            name=name,
            profile="WebOperator",
            goal="自主执行多步骤网页操作，完成复杂自动化任务",
            max_browser_steps=max_operation_steps,
            **kwargs,
        )
        self.confirm_before_submit = confirm_before_submit

    async def execute_workflow(
        self,
        steps: list[str],
        context: Optional[dict] = None,
    ) -> str:
        """
        执行多步骤操作工作流

        Args:
            steps: 操作步骤列表（自然语言描述）
            context: 上下文变量（URL、用户名等）

        Returns:
            str: 每步操作的执行结果

        Example::

            operator = WebOperator()
            result = await operator.execute_workflow([
                "1. 访问 https://github.com/trending",
                "2. 找到今日 Star 增长最多的项目",
                "3. 打开该项目的主页",
                "4. 提取项目的 README 内容",
                "5. 返回提取的内容",
            ])
        """
        steps_str = "\n".join(steps)
        context_str = f"\n\n上下文变量：{context}" if context else ""

        task = (
            f"请按照以下步骤依次执行操作：\n\n"
            f"{steps_str}"
            f"{context_str}\n\n"
            f"每步完成后简要报告结果，最后给出整体操作总结。"
        )

        logger.info(f"[{self.name}] 开始执行工作流（{len(steps)} 步）")
        return await self.run_browser_task(task)

    async def operate_github(
        self,
        repo: str,
        action: str,
        data: Optional[dict] = None,
    ) -> str:
        """
        执行 GitHub 相关操作

        Args:
            repo: 仓库名（格式：owner/repo）
            action: 操作类型："star"/"create_issue"/"fork"/"watch"
            data: 操作所需数据

        Returns:
            str: 操作结果

        Example::

            operator = WebOperator()
            # Star 仓库
            await operator.operate_github("geekan/MetaGPT", "star")
            # 创建 Issue
            await operator.operate_github(
                "geekan/MetaGPT",
                "create_issue",
                {"title": "Feature Request: xxx", "body": "..."}
            )
        """
        data = data or {}

        if action == "star":
            task = f"访问 https://github.com/{repo}，点击 Star 按钮为该仓库加星。"
        elif action == "create_issue":
            task = (
                f"访问 https://github.com/{repo}/issues/new，"
                f"填写 Issue 标题：{data.get('title', '新 Issue')}，"
                f"填写描述：{data.get('body', '')}，"
                f"然后点击 Submit new issue 提交。"
            )
        elif action == "fork":
            task = f"访问 https://github.com/{repo}，点击 Fork 按钮创建 Fork。"
        elif action == "watch":
            task = f"访问 https://github.com/{repo}，点击 Watch 按钮关注该仓库。"
        else:
            task = f"访问 GitHub 仓库 {repo}，执行操作：{action}，数据：{data}"

        return await self.run_browser_task(task)

    async def fill_and_submit(
        self,
        url: str,
        form_data: dict[str, Any],
        submit_description: str = "点击提交按钮",
        verify_success: bool = True,
    ) -> str:
        """
        填写并提交任意 Web 表单

        Args:
            url: 表单页面 URL
            form_data: 表单数据字典 {"字段描述": "值"}
            submit_description: 提交方式描述
            verify_success: 是否验证提交成功

        Returns:
            str: 操作结果

        Example::

            operator = WebOperator()
            await operator.fill_and_submit(
                url="https://example.com/contact",
                form_data={
                    "姓名输入框": "张三",
                    "邮箱输入框": "zhangsan@example.com",
                    "消息文本区域": "请问你们的产品...",
                },
                submit_description="点击发送消息按钮",
            )
        """
        fields_str = "\n".join(f"- 在{field}中填入：{value}" for field, value in form_data.items())
        verify_str = "\n- 最后验证提交是否成功（查看成功提示或跳转页面）" if verify_success else ""

        task = (
            f"访问 {url}，按以下步骤填写表单：\n"
            f"{fields_str}\n"
            f"- {submit_description}"
            f"{verify_str}"
        )

        return await self.run_browser_task(task)

    async def batch_operate(
        self,
        operations: list[dict[str, Any]],
        delay_between: float = 1.0,
    ) -> list[str]:
        """
        批量执行操作

        Args:
            operations: 操作列表，每项包含 {"url": ..., "task": ...}
            delay_between: 操作间隔秒数（反反爬虫）

        Returns:
            list[str]: 每个操作的结果列表
        """
        results = []
        for i, op in enumerate(operations):
            logger.info(f"[{self.name}] 批量操作 {i+1}/{len(operations)}")
            url = op.get("url", "")
            task_desc = op.get("task", "")

            full_task = f"访问 {url}，然后：{task_desc}" if url else task_desc
            try:
                result = await self.run_browser_task(full_task)
                results.append(result)
            except Exception as e:
                results.append(f"操作 {i+1} 失败: {e}")

            if i < len(operations) - 1:
                await asyncio.sleep(delay_between)

        return results

    async def run(self, instruction: str) -> str:
        """
        主入口：接收操作指令

        Args:
            instruction: 如 "在 GitHub 上搜索 MetaGPT，打开第一个结果，提取仓库描述"
        """
        return await self.run_browser_task(instruction)
