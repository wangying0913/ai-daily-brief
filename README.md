# AI Daily Brief · 每日 AI 简报推送

每天自动抓取三类信息，**由 AI 翻译成中文、提炼重点**，生成大白话简报并推送到你的微信：

1. **GitHub 热门 AI 项目** —— 从 Trending 榜筛选 AI/LLM/Agent 相关仓库
2. **AI 行业动态** —— TechCrunch AI 频道最新资讯（英文自动翻译总结）
3. **国内科技热点** —— IT之家最新资讯（自动提炼重点）

推送渠道支持 Server酱 / PushPlus。翻译总结用智谱 GLM-Flash（免费模型）。

## 工作方式

现在全流程已整合进一个命令：

```
python brief.py --all
  → 抓取原始数据  →  AI 分批翻译总结  →  生成简报  →  推送微信
```

每天北京时间 09:00 由 **GitHub Actions 云端**自动执行这条命令，不依赖你的电脑开机。

拆分命令（调试用）：

| 命令 | 作用 |
|---|---|
| `python brief.py --all` | **一键全流程**（定时任务用这个） |
| `python brief.py --fetch` | 只抓取原始数据存 `output/raw-日期.json` |
| `python brief.py --summarize` | 只对已有原始数据做 AI 总结，生成简报 |
| `python brief.py --push` | 只推送当天的 summary 简报 |
| `python brief.py --test-push` | 用已有简报测试微信通道 |
| `python brief.py --dry-run` | 生成但不推送 |

> 之前的 WorkBuddy 本地定时任务已暂停（保留配置），避免和云端重复推送。若要改回本地方案，把该任务恢复即可。

配置说明：密钥放在项目根目录的 `.env` 文件（已在 `.gitignore` 中，不会被提交到 GitHub）。脚本对单个数据源做了容错：某个源抓取失败会自动用 `.cache.json` 里的上次数据兜底；AI 总结失败也会用原文兜底，保证简报照常推送。

---

## 一、密钥准备

### 微信推送密钥（二选一）
- **Server酱（推荐）**：https://sct.ftqq.com 微信扫码登录，复制 **SendKey**（形如 `SCTxxxxxxxxxx`）
- **PushPlus**：https://www.pushplus.plus 微信扫码登录，复制 **token**

### 智谱 API Key（AI 翻译总结用）
1. 打开 https://bigmodel.cn ，手机号注册并**完成实名认证**
2. 控制台 → API Key → 创建，复制生成的 key（只显示一次）

---

## 二、本地运行（先验证效果）

```bash
cd ai-daily-brief
pip install -r requirements.txt

# 在项目根目录建 .env 文件，内容如下：
# PUSH_CHANNEL=serverchan
# SERVERCHAN_KEY=你的SendKey
# ZHIPU_API_KEY=你的智谱key
# ZHIPU_MODEL=glm-4-flash

# 一键跑完整流程并推送
python brief.py --all
```

生成的简报在 `output/brief-YYYY-MM-DD-summary.md`（带 AI 翻译总结的成品），原始数据存 `output/raw-YYYY-MM-DD.json`。

---

## 三、部署到 GitHub Actions（每天自动推送）

不依赖你的电脑，云端定时跑。

1. **新建 GitHub 仓库**（建议 Private），上传项目文件（含 `.github/workflows/daily.yml`）：

   ```bash
   cd ai-daily-brief
   git init
   git add .
   git commit -m "init ai daily brief"
   git remote add origin https://github.com/你的用户名/ai-daily-brief.git
   git push -u origin main
   ```

   > `.env`、`.cache.json`、`output/` 已在 `.gitignore` 中，不会上传，密钥不会泄露。

2. **配置 Secrets**：仓库 `Settings` → `Secrets and variables` → `Actions` → `New repository secret`：

   | Secret 名称 | 值 | 说明 |
   |---|---|---|
   | `ZHIPU_API_KEY` | 你的智谱 key | AI 翻译总结必填 |
   | `ZHIPU_MODEL` | `glm-4-flash` | 可留空，默认免费模型 |
   | `PUSH_CHANNEL` | `serverchan` 或 `pushplus` | 可留空，默认 serverchan |
   | `SERVERCHAN_KEY` | 你的 SendKey | 用 Server酱时填 |
   | `PUSHPLUS_TOKEN` | 你的 token | 用 PushPlus时填 |

3. **开启 Actions 权限**：`Settings` → `Actions` → `General` → 勾选 `Read and write permissions`。

4. **手动测试**：`Actions` 标签 → `AI Daily Brief` → `Run workflow`，确认微信收到带中文总结的简报。

5. **完成**：之后每天北京时间 09:00 自动推送，Actions 页面可看运行记录和简报存档。

---

## 四、自定义

改 `config.py`：

- `SUMMARY_PROMPT` —— AI 总结的风格要求（翻译/提炼重点的规则都在这里）
- `ZHIPU_MODEL` —— 想换更强的模型（如 `glm-4-plus`，收费）
- `GITHUB_AI_KEYWORDS` —— GitHub 项目的 AI 筛选关键词
- `GITHUB_LIMIT` / `AI_NEWS_LIMIT` / `CHINA_TECH_LIMIT` —— 各类条数
- `TECHCRUNCH_AI_RSS` / `ITHOME_RSS` —— 数据源（任何标准 RSS 都可以）
- 推送时间 —— 改 `.github/workflows/daily.yml` 里的 `cron`，注意是 **UTC 时间**，北京时间 = UTC + 8。每天 09:00 北京 = `0 1 * * *`。

---

## 五、常见问题

- **收不到推送**：先看 Actions 运行日志，确认没有报 `未配置 xxx KEY`；再确认密钥填对了。
- **AI 总结条目偏少**：日志会打印每批解析条数；若某批失败会自动用原文兜底，可检查智谱 key 余额/网络。
- **GitHub 抓到 0 条**：可能当天 trending 恰好没有命中关键词的项目，可放宽 `GITHUB_AI_KEYWORDS`；本机沙箱代理对 GitHub 返回 502 时会自动用缓存兜底，云端不受影响。
- **国内源抓不到**：GitHub Actions 服务器在海外，访问 IT之家可能偶尔超时，会被跳过，其余板块照常推送。
- **想改推送时间**：见上面 cron 说明。
- **RSS 抓取为空**：`fetch_rss` 默认只保留最近 36 小时条目，可把 `since_hours` 调大。
