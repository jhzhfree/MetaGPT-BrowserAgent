"""
metagpt_browser.skills - 预置技能库公共接口
"""

from metagpt_browser.skills.builtin import (
    BaseSkill,
    FormSkills,
    GitHubSkills,
    ScraperSkills,
    SearchSkills,
    get_skill,
    SKILL_REGISTRY,
)

__all__ = [
    "BaseSkill",
    "GitHubSkills",
    "SearchSkills",
    "ScraperSkills",
    "FormSkills",
    "get_skill",
    "SKILL_REGISTRY",
]
