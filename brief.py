#!/usr/bin/env python3
"""
AI 每日简报生成器

抓取三类数据，生成 Markdown 简报，推送到微信：
  1. GitHub 每日热门 AI 项目
  2. AI 行业动态（TechCrunch AI RSS）
  3. 国内科技热点（IT之家 RSS）

用法：
    python brief.py                # 生成简报并推送
    python brief.py --dry-run      # 只生成不推送（本地调试用）
    python brief.py --save-only    # 只保存到本地文件

配置通过环境变量或 .env 文件，见 config.py。
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup
import feedparser

import config

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AIDailyBrief/1.0)"}
CST = timezone(timedelta(hours=8))
CACHE_FILE = Path(__file__).parent / ".cache.json"


def _load_cache():
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
    except Exception:
        return {}


def _save_cache(cache):
    try:
        CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _safe_fetch(key, fetcher, cache):
    """单个数据源抓取失败时用缓存兜底，不影响其它数据源。"""
    try:
        result = fetcher()
        if result:
            cache[key] = result
            return result
    except Exception as e:
        print(f"  [警告] {key} 抓取失败: {e}")
    if cache.get(key):
        print(f"  [缓存] {key} 使用上次成功抓取的数据")
        return cache[key]
    return []


def fetch_github_ai_trending(limit=8):
    """抓取 GitHub 今日 trending 中与 AI 相关的项目。"""
    resp = requests.get(
        "https://github.com/trending?since=daily",
        headers=HEADERS,
        timeout=30,
    )
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    results = []

    for article in soup.select("article.Box-row"):
        link = article.select_one("h2 a")
        if not link:
            continue
        full_name = re.sub(r"\s+", "", link.get_text(strip=True))
        path = link.get("href", "").strip("/")
        desc_el = article.select_one("p")
        desc = desc_el.get_text(strip=True) if desc_el else ""
        star_els = article.select("a[href$='/stargazers']")
        total_stars = star_els[0].get_text(strip=True) if star_els else ""
        today_el = article.select_one("span.d-inline-block.float-sm-right")
        today_stars = today_el.get_text(strip=True) if today_el else ""

        blob = f"{full_name} {desc}".lower()
        if not any(kw in blob for kw in config.GITHUB_AI_KEYWORDS):
            continue

        results.append({
            "name": full_name,
            "url": f"https://github.com/{path}",
            "desc": desc,
            "stars": total_stars,
            "today": today_stars,
        })
        if len(results) >= limit:
            break

    return results


def fetch_rss(url, limit, since_hours=36):
    """抓取 RSS，只保留最近 since_hours 小时内的条目。"""
    feed = feedparser.parse(url, agent=HEADERS["User-Agent"])
    cutoff = datetime.now(timezone.utc) - timedelta(hours=since_hours)
    items = []
    for entry in feed.entries[:limit * 3]:
        published = None
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
        if published and published < cutoff:
            continue
        title = entry.get("title", "").strip()
        link = entry.get("link", "")
        if not title or not link:
            continue
        summary = re.sub(r"<[^>]+>", "", entry.get("summary", "")).strip()
        summary = re.sub(r"\s+", " ", summary)[:110]
        items.append({"title": title, "url": link, "summary": summary, "date": published})
        if len(items) >= limit:
            break
    return items


def truncate(s, n=110):
    return s if len(s) <= n else s[:n] + "…"


def render_markdown(data):
    """把抓取结果渲染成中文 Markdown 简报。"""
    now = datetime.now(CST)
    lines = [
        f"# AI 每日简报 · {now:%Y-%m-%d %A}",
        "",
        f"> 生成于 {now:%H:%M}（北京时间） · 自动生成，点击标题可跳转原文",
        "",
    ]

    lines.append("## 一、GitHub 热门 AI 项目")
    lines.append("")
    if data["github"]:
        for i, p in enumerate(data["github"], 1):
            lines.append(
                f"{i}. **[{p['name']}]({p['url']})** · {p['today']}"
            )
            lines.append(f"   {truncate(p['desc'])}")
    else:
        lines.append("_今日未抓取到符合条件的 AI 项目_")
    lines.append("")

    lines.append("## 二、AI 行业动态")
    lines.append("")
    if data["ai_news"]:
        for item in data["ai_news"]:
            lines.append(f"- **[{item['title']}]({item['url']})**")
            if item["summary"]:
                lines.append(f"  {item['summary']}")
    else:
        lines.append("_今日暂无新增动态_")
    lines.append("")

    lines.append("## 三、国内科技热点")
    lines.append("")
    if data["china_tech"]:
        for item in data["china_tech"]:
            lines.append(f"- **[{item['title']}]({item['url']})**")
    else:
        lines.append("_今日暂无新增热点_")
    lines.append("")

    lines.append("---")
    lines.append("_由 AI Daily Brief 自动生成 · 数据源：GitHub Trending / TechCrunch / IT之家_")
    return "\n".join(lines)


def push_to_wechat(title, markdown, channel=None, dry_run=False):
    """推送到微信，支持 Server酱 和 PushPlus。"""
    channel = channel or config.PUSH_CHANNEL
    if dry_run:
        print("[dry-run] 跳过推送")
        return True

    if channel == "serverchan":
        key = config.SERVERCHAN_KEY
        if not key:
            print("[错误] 未配置 SERVERCHAN_KEY")
            return False
        url = f"https://sctapi.ftqq.com/{key}.send"
        payload = {"title": title, "desp": markdown}
    elif channel == "pushplus":
        token = config.PUSHPLUS_TOKEN
        if not token:
            print("[错误] 未配置 PUSHPLUS_TOKEN")
            return False
        url = "https://www.pushplus.plus/send"
        payload = {
            "token": token,
            "title": title,
            "content": markdown,
            "template": "markdown",
        }
    else:
        print(f"[错误] 未知的推送渠道: {channel}")
        return False

    # 推送失败时重试，应对推送服务偶发的 500 / 网络抖动
    for attempt in range(1, 4):
        try:
            resp = requests.post(url, data=payload, timeout=30)
            result = resp.json()
            ok = result.get("code") in (0, 200) or result.get("success") is True
            print(f"[推送结果] 第 {attempt} 次: {result}")
            if ok:
                return True
            if attempt < 3:
                print(f"  推送未成功，{5 * attempt} 秒后重试...")
                time.sleep(5 * attempt)
        except Exception as e:
            print(f"[错误] 第 {attempt} 次推送失败: {e}")
            if attempt < 3:
                time.sleep(5 * attempt)
    print("[错误] 推送 3 次均失败")
    return False


def fetch_raw():
    """抓取原始数据，保存为 JSON 供 AI 做翻译总结。"""
    print("开始抓取数据...")
    cache = _load_cache()
    data = {
        "github": _safe_fetch("github", lambda: fetch_github_ai_trending(config.GITHUB_LIMIT), cache),
        "ai_news": _safe_fetch("ai_news", lambda: fetch_rss(config.TECHCRUNCH_AI_RSS, config.AI_NEWS_LIMIT), cache),
        "china_tech": _safe_fetch("china_tech", lambda: fetch_rss(config.ITHOME_RSS, config.CHINA_TECH_LIMIT), cache),
    }
    _save_cache(cache)
    print(f"  GitHub AI 项目: {len(data['github'])} 条")
    print(f"  AI 行业动态: {len(data['ai_news'])} 条")
    print(f"  国内科技热点: {len(data['china_tech'])} 条")

    for key in ("ai_news", "china_tech"):
        for item in data[key]:
            if "date" in item and not isinstance(item["date"], str):
                item["date"] = item["date"].isoformat() if item["date"] else ""

    today = datetime.now(CST).strftime("%Y-%m-%d")
    out_path = config.OUTPUT_DIR / f"raw-{today}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"原始数据已保存: {out_path}")
    return out_path


def build_summary_input(batch):
    """把一个批次的条目整理成带编号的文本。batch: [(编号, 类型, 条目)]。"""
    lines = []
    for ident, kind, item in batch:
        if kind == "github":
            lines.append(
                f"[{ident}] 项目名：{item['name']}；英文描述：{item.get('desc', '')}；今日新增：{item.get('today', '')}"
            )
        else:
            lines.append(
                f"[{ident}] 标题：{item['title']}；摘要：{item.get('summary', '')}"
            )
    return "\n".join(lines)


def build_batches(data, size=8):
    """把所有条目按编号打包成小批次，避免模型一次处理太多而漏项。"""
    items = []
    for prefix, key in (("G", "github"), ("N", "ai_news"), ("C", "china_tech")):
        for i, item in enumerate(data.get(key, []), 1):
            items.append((f"{prefix}{i}", key, item))
    return [items[i:i + size] for i in range(0, len(items), size)], items


def call_zhipu(prompt, timeout=150):
    """调用智谱 GLM 接口做翻译总结。"""
    key = config.ZHIPU_API_KEY
    if not key:
        raise RuntimeError("未配置 ZHIPU_API_KEY")
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    payload = {
        "model": config.ZHIPU_MODEL,
        "messages": [
            {"role": "system", "content": "你是一位专业的中文科技简报编辑，输出简洁、准确、通俗易懂。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.3,
    }
    resp = requests.post(config.ZHIPU_API_URL, headers=headers, json=payload, timeout=timeout)
    resp.raise_for_status()
    result = resp.json()
    return result["choices"][0]["message"]["content"]


def parse_ai_items(text, batch=None):
    """解析 AI 输出。按输出行顺序映射到批次真实编号，避免模型乱写编号导致覆盖。"""
    rows = []
    for raw in text.splitlines():
        m = re.match(r"^\s*\[[^\]]+\]\s*(.*)$", raw.strip())
        if not m:
            continue
        body = m.group(1).strip()
        sep = "｜" if "｜" in body else ("|" if "|" in body else None)
        if sep:
            title, summary = body.split(sep, 1)
        else:
            title, summary = body, ""
        title = re.sub(r"^(标题|中文标题)[:：]\s*", "", title).strip()
        title = re.sub(r"^\*+|\*+$", "", title).strip()
        summary = re.sub(r"^(中文总结|总结)[:：]\s*", "", summary).strip()
        rows.append((title, summary))

    parsed = {}
    for i, (title, summary) in enumerate(rows):
        if batch and i < len(batch):
            ident = batch[i][0]  # 用输入批次的真实编号，顺序一一对应
        else:
            continue
        if title:
            parsed[ident] = (title, summary)
    return parsed


def render_summary_markdown(data, parsed):
    """用 AI 的中文标题/总结 + 原始真实链接，渲染最终简报。"""
    now = datetime.now(CST)
    lines = [
        f"# AI 每日简报 · {now:%Y-%m-%d}",
        "",
        "> 每条都翻译成大白话、提炼重点，点标题可看原文。",
        "",
    ]
    sections = [
        ("一、GitHub 热门 AI 项目", "G", "github"),
        ("二、AI 行业动态", "N", "ai_news"),
        ("三、国内科技热点", "C", "china_tech"),
    ]
    for heading, prefix, key in sections:
        lines.append(f"## {heading}")
        lines.append("")
        items = data.get(key, [])
        if not items:
            lines.append("_今日暂无相关内容_")
            lines.append("")
            continue
        for i, item in enumerate(items, 1):
            ident = f"{prefix}{i}"
            fallback_title = item.get("title") or item.get("name", "")
            fallback_sum = item.get("summary") or item.get("desc", "")
            title, summary = parsed.get(ident, (fallback_title, fallback_sum))
            url = item.get("url", "")
            line = f"{i}. **[{title}]({url})**"
            if key == "github" and item.get("today"):
                line += f" · 今日 {item['today']}"
            lines.append(line)
            if summary:
                lines.append(f"   {summary}")
        lines.append("")
    lines.append("---")
    lines.append("_数据源：GitHub Trending / TechCrunch / IT之家 · 由 AI 翻译总结后推送_")
    return "\n".join(lines)


def summarize(raw_path=None):
    """读取原始数据，调用 AI 翻译总结，保存 summary 简报。"""
    today = datetime.now(CST).strftime("%Y-%m-%d")
    raw_path = Path(raw_path) if raw_path else config.OUTPUT_DIR / f"raw-{today}.json"
    if not raw_path.exists():
        raise FileNotFoundError(f"找不到原始数据: {raw_path}，请先运行 --fetch")

    data = json.loads(raw_path.read_text(encoding="utf-8"))
    batches, items = build_batches(data, size=6)
    total = len(items)

    parsed = {}
    print(f"调用 {config.ZHIPU_MODEL} 翻译总结 {total} 条内容（分 {len(batches)} 批）...")
    for idx, batch in enumerate(batches, 1):
        prompt = config.SUMMARY_PROMPT.format(data=build_summary_input(batch))
        try:
            output = call_zhipu(prompt)
            got = parse_ai_items(output, batch)
            parsed.update(got)
            print(f"  第 {idx}/{len(batches)} 批：解析 {len(got)}/{len(batch)} 条")
        except Exception as e:
            print(f"  [警告] 第 {idx} 批 AI 总结失败: {e}；该批使用原文兜底")

    print(f"AI 总结完成：成功 {len(parsed)}/{total} 条")
    if len(parsed) < total * 0.5:
        print("[警告] 解析到的总结偏少，未解析的条目将使用原文兜底")

    markdown = render_summary_markdown(data, parsed)
    out_path = config.OUTPUT_DIR / f"brief-{today}-summary.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(markdown, encoding="utf-8")
    print(f"简报已保存: {out_path}")
    return out_path


def _to_jsonable(o):
    if isinstance(o, (datetime,)):
        return o.isoformat()
    raise TypeError(f"无法序列化: {type(o)}")


def main():
    parser = argparse.ArgumentParser(description="AI 每日简报")
    parser.add_argument("--fetch", action="store_true", help="只抓取原始数据存 JSON（供 AI 总结）")
    parser.add_argument("--push", nargs="?", const="auto", metavar="文件", help="推送指定简报文件（默认当天 summary）")
    parser.add_argument("--dry-run", action="store_true", help="只生成不推送")
    parser.add_argument("--save-only", action="store_true", help="只保存到本地")
    parser.add_argument("--test-push", action="store_true", help="只推送已有简报，验证微信通道")
    parser.add_argument("--summarize", action="store_true", help="AI 翻译总结已有原始数据并生成简报")
    parser.add_argument("--all", action="store_true", help="一键全流程：抓取 → AI 总结 → 推送")
    args = parser.parse_args()

    # 无参数或 --all：走完整流程（云端定时任务使用）
    if args.all or not any(vars(args).values()):
        print("=== 全流程：抓取 → AI 翻译总结 → 推送微信 ===")
        fetch_raw()
        out = summarize()
        now = datetime.now(CST)
        ok = push_to_wechat(
            f"AI 每日简报 · {now:%m-%d}",
            out.read_text(encoding="utf-8"),
        )
        return 0 if ok else 1

    if args.fetch:
        fetch_raw()
        return 0

    if args.summarize:
        out = summarize()
        print(f"简报文件: {out}")
        return 0

    if args.push:
        if args.push == "auto":
            today = datetime.now(CST).strftime("%Y-%m-%d")
            candidates = list(config.OUTPUT_DIR.glob(f"brief-{today}*summary*.md"))
            if not candidates:
                candidates = list(config.OUTPUT_DIR.glob(f"brief-{today}*.md"))
        else:
            candidates = [Path(args.push)]
        if not candidates:
            print("[错误] 没有找到可推送的简报文件")
            return 1
        target = candidates[-1]
        markdown = target.read_text(encoding="utf-8")
        print(f"推送简报: {target}")
        now = datetime.now(CST)
        return 0 if push_to_wechat(f"AI 每日简报 · {now:%m-%d}", markdown) else 1

    if args.test_push:
        files = sorted(config.OUTPUT_DIR.glob("brief-*.md"))
        if not files:
            print("[错误] 没有可推送的简报，请先运行 python brief.py --save-only")
            return 1
        markdown = files[-1].read_text(encoding="utf-8")
        print(f"使用简报: {files[-1]}")
        title = f"AI 每日简报 · 推送测试"
        return 0 if push_to_wechat(title, markdown) else 1

    print("开始抓取数据...")
    cache = _load_cache()
    data = {
        "github": _safe_fetch("github", lambda: fetch_github_ai_trending(config.GITHUB_LIMIT), cache),
        "ai_news": _safe_fetch("ai_news", lambda: fetch_rss(config.TECHCRUNCH_AI_RSS, config.AI_NEWS_LIMIT), cache),
        "china_tech": _safe_fetch("china_tech", lambda: fetch_rss(config.ITHOME_RSS, config.CHINA_TECH_LIMIT), cache),
    }
    _save_cache(cache)
    print(f"  GitHub AI 项目: {len(data['github'])} 条")
    print(f"  AI 行业动态: {len(data['ai_news'])} 条")
    print(f"  国内科技热点: {len(data['china_tech'])} 条")

    markdown = render_markdown(data)
    today = datetime.now(CST).strftime("%Y-%m-%d")
    out_path = config.OUTPUT_DIR / f"brief-{today}.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(markdown, encoding="utf-8")
    print(f"简报已保存: {out_path}")

    if args.save_only:
        return 0

    now = datetime.now(CST)
    title = f"AI 每日简报 · {now:%m-%d}"
    ok = push_to_wechat(title, markdown, dry_run=args.dry_run)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
