# MetaGPT-BrowserAgent

> MetaGPT + browser-use 深度整合框架：让 MetaGPT 天生具备自主浏览器控制能力

[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org)
[![MetaGPT](https://img.shields.io/badge/MetaGPT-0.9+-green.svg)](https://github.com/geekan/MetaGPT)
[![browser-use](https://img.shields.io/badge/browser--use-0.2+-orange.svg)](https://github.com/browser-use/browser-use)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## 概述

MetaGPT-BrowserAgent 将 [browser-use](https://github.com/browser-use/browser-use) 的核心能力深度集成到 [MetaGPT](https://github.com/geekan/MetaGPT) 框架中，使 MetaGPT 的所有角色（Role）天生具备自主浏览器控制能力，无需额外配置即可执行网页操作、信息提取、自动化测试等任务。

**核心特性**：零侵入集成、浏览器会话池、统一工具注册、视觉感知、预置技能库、流式执行追踪。

## 核心架构

```
MetaGPT-BrowserAgent
├── metagpt_browser/                   # 核心整合层
│   ├── core/
│   │   ├── browser_agent.py           # BrowserAgent - 浏览器增强的 MetaGPT Role
│   │   ├── browser_context_manager.py # 浏览器上下文生命周期管理
│   │   └── session_pool.py            # 浏览器会话池（多任务并发）
│   ├── actions/
│   │   ├── browse_action.py           # 网页浏览 Action
│   │   ├── extract_action.py          # 内容提取 Action
│   │   ├── form_action.py             # 表单操作 Action
│   │   ├── search_action.py           # 搜索执行 Action
│   │   └── screenshot_action.py       # 截图 Action
│   ├── roles/
│   │   ├── web_researcher.py          # 网页研究员角色
│   │   ├── web_tester.py              # 自动化测试员角色
│   │   ├── web_scraper.py             # 数据爬取员角色
│   │   └── web_operator.py            # 网页操作员角色
│   ├── tools/
│   │   ├── browser_tool.py            # MetaGPT Tool 封装的浏览器工具集
│   │   └── dom_tool.py                # DOM 操作工具
│   └── utils/
│       ├── page_parser.py             # 页面内容解析
│       └── action_builder.py          # Action 构建辅助工具
├── examples/                          # 使用示例
├── tests/                             # 测试套件
├── configs/                           # 配置模板
└── docs/                              # 文档
```

## 特性亮点

- **零侵入集成**：不修改 MetaGPT 和 browser-use 原始代码，通过组合模式整合
- **浏览器会话池**：支持多角色并发使用浏览器，自动管理资源
- **统一 Tool 注册**：browser-use 能力通过 MetaGPT `@register_tool` 完整接入工具注册表
- **视觉感知**：支持截图 + LLM 视觉分析，理解复杂页面布局
- **丰富预置技能**：搜索、表单填写、内容提取、自动化测试等开箱即用
- **流式执行追踪**：每步操作可观测，支持日志、截图记录

## 快速开始（免费，无需信用卡）

**Step 1：安装依赖**

```bash
pip install browser-use playwright langchain-groq loguru rich python-dotenv
playwright install chromium
```

**Step 2：配置免费 Groq API Key（完全免费，无需信用卡）**

```bash
export GROQ_API_KEY=your_key_here
# 获取地址: https://console.groq.com/keys
```

**Step 3：运行示例**

```bash
python examples/quick_start.py
```

**直接使用基础浏览器工具（无需 API Key）**

```python
import asyncio
from metagpt_browser.tools.browser_tool import BrowserNavigateTool, BrowserExtractTool

async def main():
    nav = BrowserNavigateTool()
    extract = BrowserExtractTool()
    await nav.goto("https://github.com/trending")
    text = await extract.get_text("body", max_length=5000)
    print(text)

asyncio.run(main())
```

## 完整安装（含 MetaGPT）

```bash
pip install -e ".[all]"
playwright install chromium
```

## 支持的 LLM

| Provider   | 费用 | 速度 | 配置难度 | 推荐场景 |
|-----------|------|------|---------|---------|
| **Groq**  | 免费  | 极快 | 极简     | 日常使用（推荐） |
| DeepSeek  | 便宜 | 快   | 简单     | 复杂推理任务 |
| OpenAI    | 付费 | 快   | 简单     | 最高质量需求 |
| Anthropic | 付费 | 中   | 简单     | Claude 系列 |
| Ollama    | 免费 | 取决于本地硬件 | 中等 | 完全离线部署 |

## 依赖

- Python >= 3.10
- browser-use >= 0.2.0
- playwright >= 1.40.0
- groq >= 1.0.0（Groq 免费 LLM，推荐）
