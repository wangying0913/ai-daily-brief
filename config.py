"""
配置文件

本地运行：直接改下面的值，或在同目录建一个 .env 文件填写密钥。
GitHub Actions：在仓库 Settings -> Secrets and variables -> Actions 中配置同名 Secret。
"""

import os
from pathlib import Path

# 简易读取 .env 文件（不引入额外依赖，仅本地开发用）
_env_file = Path(__file__).parent / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

# ---------- 推送渠道 ----------
# 可选值: "serverchan" 或 "pushplus"
PUSH_CHANNEL = os.getenv("PUSH_CHANNEL", "serverchan")

# Server酱 SendKey：https://sct.ftqq.com 扫码登录后复制
SERVERCHAN_KEY = os.getenv("SERVERCHAN_KEY", "")

# PushPlus token：https://www.pushplus.plus 微信登录后复制
PUSHPLUS_TOKEN = os.getenv("PUSHPLUS_TOKEN", "")

# ---------- AI 翻译总结（智谱 GLM）----------
# 在 https://bigmodel.cn 申请，用于把英文新闻翻成中文大白话并提炼重点
ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY", "")
ZHIPU_MODEL = os.getenv("ZHIPU_MODEL", "glm-4-flash")  # 免费模型
ZHIPU_API_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"

# 总结提示词：让模型翻译成中文、提炼重点，并保留编号供程序拼回真实链接
SUMMARY_PROMPT = """你是一位中文科技简报编辑。请把下面的资讯加工成给中文读者看的通俗简报。

严格要求：
1. 所有英文内容必须翻译成通顺、地道的中文，不要保留英文原文。
2. 每条提炼重点：用大白话讲清楚"这条说了什么、为什么值得关注"，不要直译摘要，1-2句话。GitHub 项目要说明做什么、适合谁用。
3. 严格按下面的格式输出，每条占一行，编号原样保留，不遗漏、不合并、不改号：
[G1] 简短中文标题｜1-2句大白话总结
用全角竖线"｜"分隔标题和总结。标题必须简短（不超过16字），只写项目名或核心事件，不要把描述、点赞数塞进标题。
4. 不要输出任何额外说明、代码块、Markdown 符号或链接。只输出这些条目。

原始数据：
{data}
"""

# ---------- 数据源 ----------
TECHCRUNCH_AI_RSS = "https://techcrunch.com/category/artificial-intelligence/feed/"
ITHOME_RSS = "https://www.ithome.com/rss/"

# GitHub trending 里用于判断"AI 相关"的关键词（小写）
GITHUB_AI_KEYWORDS = [
    "ai", "llm", "agent", "gpt", "claude", "deepseek", "model",
    "machine learning", "neural", "diffusion", "transformer", "inference",
    "rag", "embedding", "多模态", "大模型", "智能体", "推理",
]

# 各类内容抓取条数上限
GITHUB_LIMIT = 8
AI_NEWS_LIMIT = 6
CHINA_TECH_LIMIT = 10

# 简报输出目录
OUTPUT_DIR = Path(__file__).parent / "output"
