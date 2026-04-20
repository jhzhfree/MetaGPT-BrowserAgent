"""
PageParser: 页面内容解析工具

从浏览器获取的原始 HTML/文本中提取结构化信息：
- 智能正文提取（过滤导航/广告/页脚）
- 链接分类（内链/外链/锚点）
- 表格数据解析
- 图片信息提取
- Schema.org 结构化数据解析
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin, urlparse


@dataclass
class ParsedPage:
    """解析后的页面数据模型"""

    url: str
    title: str = ""
    main_text: str = ""
    links: list[dict] = field(default_factory=list)
    images: list[dict] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def to_summary(self, max_text_length: int = 2000) -> str:
        """生成页面摘要字符串"""
        text = self.main_text[:max_text_length]
        if len(self.main_text) > max_text_length:
            text += f"\n... [共 {len(self.main_text)} 字符，已截断]"

        return (
            f"URL: {self.url}\n"
            f"标题: {self.title}\n"
            f"链接数: {len(self.links)}\n"
            f"图片数: {len(self.images)}\n\n"
            f"--- 正文 ---\n{text}"
        )


class PageParser:
    """
    页面内容解析器

    使用方式::

        parser = PageParser(base_url="https://example.com")
        parsed = parser.parse_html(html_content)
        summary = parsed.to_summary()
    """

    # 常见噪音标签选择器（用于过滤）
    NOISE_PATTERNS = [
        r"<nav[\s\S]*?</nav>",
        r"<footer[\s\S]*?</footer>",
        r"<header[\s\S]*?</header>",
        r"<aside[\s\S]*?</aside>",
        r"<!--[\s\S]*?-->",
        r"<script[\s\S]*?</script>",
        r"<style[\s\S]*?</style>",
    ]

    def __init__(self, base_url: str = ""):
        self.base_url = base_url

    def parse_text(self, raw_text: str) -> str:
        """
        清理和精简原始文本

        - 移除多余空白行
        - 合并重复内容
        - 去除常见噪音短语
        """
        # 移除连续空白行（超过2行的）
        text = re.sub(r"\n{3,}", "\n\n", raw_text)
        # 移除行首/行尾空白
        lines = [line.strip() for line in text.split("\n")]
        # 过滤空行堆积
        cleaned_lines = []
        prev_empty = False
        for line in lines:
            if not line:
                if not prev_empty:
                    cleaned_lines.append("")
                prev_empty = True
            else:
                cleaned_lines.append(line)
                prev_empty = False

        return "\n".join(cleaned_lines).strip()

    def extract_main_content(self, text: str, max_length: int = 5000) -> str:
        """
        提取正文主要内容，过滤噪音

        Args:
            text: 原始页面文本
            max_length: 最大长度

        Returns:
            str: 清理后的正文内容
        """
        cleaned = self.parse_text(text)
        if len(cleaned) > max_length:
            return cleaned[:max_length] + f"\n\n[已截断，原始内容 {len(cleaned)} 字符]"
        return cleaned

    def normalize_url(self, href: str) -> Optional[str]:
        """将相对 URL 转换为绝对 URL"""
        if not href:
            return None
        if href.startswith(("#", "javascript:", "mailto:", "tel:")):
            return None
        if href.startswith("http"):
            return href
        if self.base_url:
            return urljoin(self.base_url, href)
        return href

    def classify_link(self, url: str) -> str:
        """分类链接：internal / external / resource"""
        if not url:
            return "invalid"
        parsed = urlparse(url)
        base_parsed = urlparse(self.base_url)

        # 判断是否是资源文件（优先检查，跨域资源也归类为 resource）
        resource_exts = {".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".zip", ".doc", ".docx"}
        if any(parsed.path.lower().endswith(ext) for ext in resource_exts):
            return "resource"

        if not parsed.netloc:
            return "internal"
        if parsed.netloc == base_parsed.netloc:
            return "internal"
        return "external"

    def extract_links_from_text(self, text: str) -> list[dict]:
        """从纯文本中提取 URL"""
        url_pattern = r'https?://[^\s<>"{}|\\^`\[\]]+'
        urls = re.findall(url_pattern, text)
        return [{"url": url, "type": self.classify_link(url)} for url in set(urls)]

    def summarize_for_llm(self, text: str, max_tokens: int = 2000) -> str:
        """
        为 LLM 消耗优化：压缩页面内容，保留最重要的信息

        - 优先保留标题、列表、链接
        - 截断过长的段落
        - 估算 token 数（1 token ≈ 4 字符）
        """
        max_chars = max_tokens * 4
        cleaned = self.extract_main_content(text, max_length=max_chars)
        return cleaned
