"""
WebResearcher: 具备浏览器能力的网页研究员角色

职责：
- 根据研究任务自主搜索相关网页
- 深度阅读多个来源并提炼关键信息
- 生成结构化的研究报告
- 支持与 MetaGPT Team 协同工作

典型使用场景：
- 竞品分析：自动浏览竞品官网，提取产品特性对比
- 技术调研：搜索技术文档、GitHub 仓库，整理关键信息
- 市场调研：收集行业数据、新闻动态
- 论文阅读：访问 arXiv/论文网站，提取摘要和结论
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from metagpt_browser.core.browser_agent import BrowserAgent

logger = logging.getLogger(__name__)


class WebResearcher(BrowserAgent):
    """
    网页研究员 —— 自主搜索、阅读、整理信息

    继承 BrowserAgent，具备完整的浏览器控制能力，
    专注于信息收集和研究报告生成。

    使用示例::

        researcher = WebResearcher()
        report = await researcher.research(
            topic="AI Agent 框架对比",
            sources=["https://github.com/geekan/MetaGPT", "https://github.com/crewAIInc/crewAI"],
            focus_points=["核心特性", "Star 数量", "适用场景"]
        )

    或使用 MetaGPT Team 协作::

        from metagpt.team import Team
        team = Team()
        team.hire([WebResearcher(), ProductManager()])
        await team.run("分析 AI 编程工具市场现状")
    """

    ROLE_PROFILE = "WebResearcher"
    ROLE_GOAL = "通过自主浏览网页收集、分析和整理信息，生成高质量研究报告"
    RESEARCH_PROMPT_TEMPLATE = """
你是一位专业的网络研究员，擅长从互联网收集和整理信息。

## 研究任务
{topic}

## 研究要点
{focus_points}

## 已收集的原始信息
{raw_data}

## 要求
请基于以上信息，生成一份结构清晰的研究报告，包含：
1. 核心发现摘要（3-5 条关键结论）
2. 详细分析（按研究要点分类整理）
3. 信息来源列表
4. 建议和结论

请使用 Markdown 格式输出报告。
"""

    def __init__(
        self,
        name: str = "WebResearcher",
        max_sources: int = 5,
        search_depth: int = 2,
        **kwargs,
    ):
        super().__init__(
            name=name,
            profile=self.ROLE_PROFILE,
            goal=self.ROLE_GOAL,
            **kwargs,
        )
        self.max_sources = max_sources
        self.search_depth = search_depth

    async def research(
        self,
        topic: str,
        sources: Optional[list[str]] = None,
        focus_points: Optional[list[str]] = None,
        auto_search: bool = True,
    ) -> str:
        """
        执行研究任务

        Args:
            topic: 研究主题
            sources: 指定信息源 URL 列表（可选，不填则自动搜索）
            focus_points: 研究关注点列表（可选）
            auto_search: 是否自动搜索相关网页（默认 True）

        Returns:
            str: 结构化研究报告（Markdown 格式）
        """
        logger.info(f"[{self.name}] 开始研究: {topic}")
        focus_str = "\n".join(f"- {p}" for p in (focus_points or ["全面了解"]))

        # 构建 browser-use Agent 任务
        task = self._build_research_task(topic, sources, focus_points, auto_search)
        raw_data = await self.run_browser_task(task)

        # 生成研究报告
        report = await self._generate_report(topic, focus_str, raw_data)
        logger.info(f"[{self.name}] 研究完成，报告长度: {len(report)} 字符")
        return report

    def _build_research_task(
        self,
        topic: str,
        sources: Optional[list[str]],
        focus_points: Optional[list[str]],
        auto_search: bool,
    ) -> str:
        """构建传递给 browser-use Agent 的研究任务描述"""
        focus_str = "、".join(focus_points or ["核心特性", "最新进展", "应用场景"])

        if sources:
            source_list = "\n".join(f"- {url}" for url in sources[:self.max_sources])
            return (
                f"请研究主题：{topic}\n\n"
                f"研究要点：{focus_str}\n\n"
                f"请访问以下网页并提取关键信息：\n{source_list}\n\n"
                f"对每个网页，请提取：页面标题、核心内容、关键数据。"
                f"最后整合所有信息，生成结构化摘要。"
            )
        elif auto_search:
            return (
                f"请研究主题：{topic}\n\n"
                f"研究要点：{focus_str}\n\n"
                f"步骤：\n"
                f"1. 使用 Google 搜索：{topic}\n"
                f"2. 打开前 {min(self.max_sources, 3)} 个相关结果\n"
                f"3. 提取每个页面的核心信息\n"
                f"4. 汇总并返回结构化摘要"
            )
        else:
            return f"请收集关于「{topic}」的信息，重点关注：{focus_str}"

    async def _generate_report(self, topic: str, focus_str: str, raw_data: str) -> str:
        """基于原始数据生成研究报告"""
        # 如果 MetaGPT LLM 可用，使用 LLM 生成报告
        try:
            from metagpt.llm import LLM  # type: ignore

            llm = LLM()
            prompt = self.RESEARCH_PROMPT_TEMPLATE.format(
                topic=topic,
                focus_points=focus_str,
                raw_data=raw_data[:8000],
            )
            report = await llm.aask(prompt)
            return report
        except ImportError:
            # MetaGPT 未安装，直接返回原始数据
            return f"# 研究报告：{topic}\n\n{raw_data}"
        except Exception as e:
            logger.warning(f"LLM 生成报告失败，返回原始数据: {e}")
            return f"# 研究报告：{topic}\n\n{raw_data}"

    async def run(self, instruction: str) -> str:
        """
        主入口：接收研究指令并执行

        Args:
            instruction: 研究指令，如 "调研 LangChain 和 LlamaIndex 的区别"

        Returns:
            str: 研究报告
        """
        return await self.research(topic=instruction, auto_search=True)
