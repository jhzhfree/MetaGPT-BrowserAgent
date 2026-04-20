# MetaGPT-BrowserAgent 架构设计文档

## 1. 整体架构

```
┌─────────────────────────────────────────────────────────────────────┐
│                     MetaGPT-BrowserAgent                            │
│                  "让 MetaGPT 天生具备浏览器控制能力"                   │
└─────────────────────────────────────────────────────────────────────┘

        用户指令
           │
           ▼
┌──────────────────────┐     ┌──────────────────────────────────────┐
│    MetaGPT Team      │────▶│         BrowserAgent Roles           │
│  (可选，多角色协作)   │     │  WebResearcher / WebTester           │
│  ProductManager      │◀────│  WebScraper   / WebOperator          │
│  Engineer            │     └──────────────┬───────────────────────┘
│  Architect           │                    │ run_browser_task()
└──────────────────────┘                    │
                                            ▼
                              ┌─────────────────────────┐
                              │   browser-use Agent     │
                              │  (智能浏览器执行引擎)    │
                              │  - 任务规划              │
                              │  - 步骤决策              │
                              │  - 视觉感知              │
                              │  - 错误恢复              │
                              └───────────┬─────────────┘
                                          │
                              ┌───────────▼─────────────┐
                              │  BrowserContextManager  │
                              │  (浏览器会话池)          │
                              │  - 懒初始化              │
                              │  - 并发安全              │
                              │  - 自动释放              │
                              └───────────┬─────────────┘
                                          │
                              ┌───────────▼─────────────┐
                              │    Playwright Browser   │
                              │    (Chromium 实例)       │
                              └─────────────────────────┘
```

## 2. 模块分层设计

```
metagpt_browser/
│
├── core/                          # 核心层（最底层）
│   ├── browser_agent.py           # BrowserAgent 基类
│   │   ├── run_browser_task()     # 统一浏览器任务接口
│   │   ├── _build_browser_use_agent()  # 构建 browser-use Agent
│   │   └── _build_llm()          # 适配多种 LLM 提供商
│   │
│   └── browser_context_manager.py # 资源管理层
│       ├── acquire()              # 从池获取会话
│       ├── release()              # 归还会话到池
│       └── session_context()      # 上下文管理器
│
├── tools/                         # 工具层（原子操作）
│   └── browser_tool.py
│       ├── BrowserNavigateTool    # goto/go_back/go_forward/refresh
│       ├── BrowserInteractTool    # click/type_text/scroll/hover/press_key
│       ├── BrowserExtractTool     # get_text/get_links/screenshot/get_html
│       └── BrowserSearchTool      # web_search/search_and_open
│           └── _try_register_tools() → MetaGPT ToolRegistry
│
├── actions/                       # Action 层（语义操作）
│   └── browser_actions.py
│       ├── BrowseAction           # 浏览页面
│       ├── ExtractAction          # 提取内容
│       ├── FormAction             # 表单操作
│       ├── SearchAction           # 搜索
│       └── ScreenshotAction       # 截图
│
├── roles/                         # 角色层（业务角色）
│   ├── web_researcher.py          # WebResearcher（研究员）
│   ├── web_tester.py              # WebTester（测试员）
│   ├── web_scraper.py             # WebScraper（爬取员）
│   └── web_operator.py            # WebOperator（操作员）
│
└── utils/                         # 工具函数
    └── page_parser.py             # PageParser（内容解析）
```

## 3. 与 MetaGPT 的集成点

### 3.1 工具注册（Tool Registry）

```python
# metagpt_browser/tools/browser_tool.py 在模块导入时自动执行：
from metagpt.tools.tool_registry import register_tool

register_tool(tags=["browser", "navigate"])(BrowserNavigateTool)
register_tool(tags=["browser", "interact"])(BrowserInteractTool)
register_tool(tags=["browser", "extract"])(BrowserExtractTool)
register_tool(tags=["browser", "search", "web"])(BrowserSearchTool)
```

注册后，MetaGPT 的 DataInterpreter 等角色可以通过 `get_tools(tag="browser")` 获取所有浏览器工具，并在代码生成时自动引用。

### 3.2 角色集成（Role Integration）

```python
# BrowserAgent 继承自 Python 标准类（不直接依赖 MetaGPT Role）
# 这样设计确保在没有 MetaGPT 时仍可独立使用
class BrowserAgent:
    async def run_browser_task(self, task: str) -> str: ...
    async def run(self, instruction: str) -> str: ...

# 与 MetaGPT Team 的集成通过鸭子类型实现
# MetaGPT Team.hire() 接受任何具有 run() 方法的对象
```

### 3.3 LLM 适配层

```
MetaGPT LLM Config → BrowserAgent._build_llm()
    ├── langchain_openai.ChatOpenAI（OpenAI/DeepSeek/Qwen/Ollama）
    ├── langchain_anthropic.ChatAnthropic
    └── 环境变量自动推断（browser-use 默认行为）
```

## 4. browser-use 集成方式

### 核心集成原理

```python
# MetaGPT-BrowserAgent 复用 browser-use 的 Agent 作为执行引擎

from browser_use import Agent as BUAgent, BrowserSession

# 1. 创建持久化浏览器会话（池化管理）
session = BrowserSession(browser_profile=profile)
await session.start()

# 2. 将任务传递给 browser-use Agent
agent = BUAgent(
    task=task,          # 自然语言任务
    llm=llm,            # LLM 实例
    browser=session,    # 复用已有会话（避免重复启动浏览器）
    max_steps=20,       # 防止无限循环
    use_vision=True,    # 视觉感知
)

# 3. 执行任务
history = await agent.run()
result = history.final_result()
```

### browser-use 贡献的核心能力

| 能力 | 描述 |
|------|------|
| 自主任务规划 | 将自然语言任务分解为浏览器操作步骤 |
| DOM 智能理解 | 理解页面结构，定位目标元素 |
| 视觉感知 | 截图 + LLM 视觉分析，处理复杂 UI |
| 错误恢复 | 自动检测失败并调整策略 |
| 循环检测 | 防止陷入无限重复操作 |
| 历史记录 | 记录每步操作的状态和结果 |

## 5. 设计决策与权衡

### 5.1 为什么用组合而非继承？

```
❌ 继承方式（不推荐）：
class BrowserAgent(MetaGPT.Role, browser_use.Agent):
    # 多重继承导致 MRO 复杂，两个框架耦合太深
    # MetaGPT 或 browser-use 版本升级可能破坏继承链

✅ 组合方式（采用）：
class BrowserAgent:
    def __init__(self):
        self._browser_use_agent = None  # 内部组合 browser-use

    async def run_browser_task(self, task: str) -> str:
        agent = await self._build_browser_use_agent(task)
        return await agent.run()
```

### 5.2 为什么设计会话池？

- **问题**：每次任务都新建 Playwright 进程，启动耗时 2-3 秒
- **解决**：BrowserContextManager 维护会话池，复用已有浏览器进程
- **效果**：第二次任务起，浏览器启动时间 < 100ms

### 5.3 为什么工具层是独立的？

- **可测试性**：工具层可以独立 Mock，无需启动真实浏览器
- **可组合性**：Action 层可以自由组合多个工具
- **MetaGPT 兼容**：工具层通过 @register_tool 注册后，MetaGPT DataInterpreter 可自动调用

## 6. 扩展指南

### 添加新角色

```python
from metagpt_browser.core.browser_agent import BrowserAgent

class WebMonitor(BrowserAgent):
    """网页监控角色：定期检查页面变化"""

    def __init__(self, **kwargs):
        super().__init__(name="WebMonitor", **kwargs)

    async def monitor(self, url: str, check_interval: int = 60) -> None:
        import asyncio
        while True:
            result = await self.run_browser_task(
                f"访问 {url}，提取页面主要内容，检测是否有新内容"
            )
            print(result)
            await asyncio.sleep(check_interval)
```

### 添加新工具

```python
from metagpt.tools.tool_registry import register_tool

@register_tool(tags=["browser", "custom"])
class BrowserDownloadTool:
    """文件下载工具"""

    async def download(self, url: str, save_dir: str = "/tmp") -> str:
        """下载指定 URL 的文件"""
        # ... 实现下载逻辑
```

### 自定义 LLM

```python
from metagpt_browser.core.browser_agent import BrowserAgent
from langchain_anthropic import ChatAnthropic

class ClaudeBrowserAgent(BrowserAgent):
    def _build_llm(self):
        return ChatAnthropic(model="claude-3-5-sonnet-20241022")
```
