#!/usr/bin/env python3
"""
MetaGPT-BrowserAgent 启动检查脚本

运行方式：
    python3 startup_check.py

会依次检查：
1. Python 版本
2. 必需依赖包
3. LLM API 连通性（Groq/DeepSeek）
4. Playwright 浏览器安装
5. 配置文件加载
6. 完整导入链
7. 浏览器启动（headless）
8. LLM 端到端调用（可选，需要 API Key）
"""

import subprocess
import sys
import os

def run_check(name: str, fn):
    """运行单个检查"""
    try:
        result = fn()
        status = "PASS" if result is True else ("WARN" if result is None else "FAIL")
        icon = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌"}[status]
        print(f"  {icon} {name}: {result if isinstance(result, str) else status}")
        return result is not False
    except Exception as e:
        print(f"  ❌ {name}: ❗{e}")
        return False

def check_python():
    v = sys.version_info
    if v >= (3, 10):
        return f"Python {v.major}.{v.minor}.{v.micro} ✓"
    return f"Python {v.major}.{v.minor} (需要 3.10+)"[:50]

def check_import(module, pkg=None):
    try:
        __import__(module)
        return f"{module} ✓"
    except ImportError as e:
        pkg_name = pkg or module.split(".")[0]
        return f"❗ 需要: pip install {pkg_name} — {e}"

def check_groq_connectivity():
    try:
        import httpx
        r = httpx.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": "Bearer test"},
            timeout=8,
        )
        if "Invalid API Key" in r.text:
            return "Groq API 可达 ✓（需要真实 API Key）"
        return f"Groq API: {r.status_code}"
    except Exception as e:
        return f"Groq API 不可达: {e}"

def check_deepseek_connectivity():
    try:
        import httpx
        r = httpx.get(
            "https://api.deepseek.com/",
            timeout=8,
        )
        return f"DeepSeek API 可达 ✓ ({r.status_code})"
    except Exception as e:
        return f"DeepSeek API: {e}"

def check_playwright():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto("about:blank")
            browser.close()
        return "Playwright Chromium ✓"
    except Exception as e:
        return f"Playwright: {e}"

def check_config_load():
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from metagpt_browser.config import Settings
        cfg = Settings.load()
        has_key = bool(cfg.llm.api_key)
        return f"配置加载 ✓ (API Key: {'已设置' if has_key else '❗ 未设置 — 请配置 .env'})"
    except Exception as e:
        return f"配置加载失败: {e}"

def check_full_import_chain():
    modules = [
        ("metagpt_browser", None),
        ("metagpt_browser.config", None),
        ("metagpt_browser.core.browser_agent", None),
        ("metagpt_browser.core.browser_context_manager", None),
        ("metagpt_browser.tools.browser_tool", None),
        ("metagpt_browser.actions.browser_actions", None),
        ("metagpt_browser.roles.web_researcher", None),
        ("metagpt_browser.roles.web_scraper", None),
        ("metagpt_browser.roles.web_tester", None),
        ("metagpt_browser.roles.web_operator", None),
        ("metagpt_browser.skills", None),
    ]
    ok, fail = 0, []
    for mod, pkg in modules:
        try:
            __import__(mod)
            ok += 1
        except ImportError as e:
            fail.append(f"{mod}: {e}")
    return f"导入链: {ok}/{len(modules)} ✓" if not fail else f"失败: {fail[0][:80]}"

def check_browser_startup():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto("https://example.com", timeout=15_000)
            title = page.title()
            browser.close()
        return f"浏览器启动 ✓ (example.com → {title})"
    except Exception as e:
        return f"浏览器启动失败: {e}"

def check_llm_call():
    """需要真实的 API Key，运行可选"""
    try:
        from metagpt_browser.config import Settings
        cfg = Settings.load()
        if not cfg.llm.api_key:
            return None  # WARN: skip
        llm = cfg.llm.get_llm_instance()
        if hasattr(llm, "invoke"):
            result = llm.invoke("Say 'hello' in one word")
            return f"LLM 调用 ✓ (model: {getattr(llm, 'model_name', cfg.llm.model)})"
        return "LLM 不可调用"
    except Exception as e:
        return f"LLM 调用失败: {e}"

def main():
    print("=" * 60)
    print("MetaGPT-BrowserAgent 启动检查")
    print("=" * 60)

    print("\n📦 基础环境")
    run_check("Python 版本", check_python)
    run_check("browser-use", lambda: check_import("browser_use", "browser-use"))
    run_check("playwright", lambda: check_import("playwright", "playwright"))
    run_check("langchain-groq", lambda: check_import("langchain_groq", "langchain-groq"))
    run_check("groq", lambda: check_import("groq", "groq"))
    run_check("loguru", lambda: check_import("loguru", "loguru"))
    run_check("rich", lambda: check_import("rich", "rich"))

    print("\n🌐 API 连通性")
    run_check("Groq API", check_groq_connectivity)
    run_check("DeepSeek API", check_deepseek_connectivity)

    print("\n🔧 配置与导入")
    run_check("配置文件加载", check_config_load)
    run_check("完整导入链", check_full_import_chain)

    print("\n🖥️ 浏览器")
    run_check("Playwright 浏览器", check_playwright)
    run_check("浏览器启动测试", check_browser_startup)

    print("\n🤖 LLM（需要 API Key）")
    result = run_check("LLM 端到端调用", check_llm_call)
    if result is None:
        print("  ⏭️ 跳过（需要配置 GROQ_API_KEY）")

    print("\n" + "=" * 60)
    print("提示：")
    print("  1. 配置 .env: cp .env.example .env")
    print("  2. 获取免费 Groq Key: https://console.groq.com/keys")
    print("  3. 运行示例: python3 examples/quick_start.py")
    print("=" * 60)

if __name__ == "__main__":
    main()
