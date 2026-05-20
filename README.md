# amazon-review-insight

输入 Amazon 商品链接（amazon.ae / amazon.com）抓取最近 N 条评论（默认 100），输出：

- reviews.csv（结构化评论明细）
- fetch_meta.json（抓取元信息）

## 新手安装向导（从 0 到运行）

### 前置要求

- Git
- Python 3.9+（建议 3.10/3.11/3.12）与 pip
- 可见浏览器环境（Amazon 登录/验证码接管需要）

注意：不要把 URL 放在反引号里（`...`），反引号会触发命令替换导致执行失败。

### macOS / Linux

1) 克隆并进入目录：

```bash
git clone https://github.com/<YOUR_GITHUB_USERNAME>/amazon-review-insight.git
cd amazon-review-insight
```

2) 建议创建虚拟环境（可选但推荐）：

```bash
python3 -m venv .venv
source .venv/bin/activate
```

3) 安装抓取依赖 + Playwright 浏览器：

```bash
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
```

4) 安装洞察依赖（用于 quick-insight 生成 HTML）：

```bash
python3 -m pip install -r requirements-insights.txt
```

### Windows（PowerShell）

1) 克隆并进入目录：

```powershell
git clone https://github.com/<YOUR_GITHUB_USERNAME>/amazon-review-insight.git
cd amazon-review-insight
```

2) 建议创建虚拟环境（可选但推荐）：

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
```

3) 安装抓取依赖 + Playwright 浏览器：

```powershell
py -3 -m pip install -r requirements.txt
py -3 -m playwright install chromium
```

4) 安装洞察依赖（用于 quick-insight 生成 HTML）：

```powershell
py -3 -m pip install -r requirements-insights.txt
```

## Quickstart（抓取 + 快速洞察）

1) 抓取最近 N 条评论：

macOS / Linux：

```bash
PYTHONPATH=src python3 -m amazon_review_insight run --url "https://www.amazon.ae/product-reviews/<ASIN>" --limit 50
```

Windows PowerShell：

```powershell
$env:PYTHONPATH="src"
py -3 -m amazon_review_insight run --url "https://www.amazon.ae/product-reviews/<ASIN>" --limit 50
```

2) 如遇登录/验证码，终端会提示：

`ACTION REQUIRED: Amazon requires login or captcha verification.`

在弹出的浏览器窗口完成验证后回到终端按 Enter。

3) 抓取结束后会提示是否生成 quick-insight：

`Will you allow me to do a quick data insight? Y/N`

输入 `Y` 后会生成 `pivot_avg_heatmap_compact_clean.html` 并输出打开命令。

macOS：

```bash
open /abs/path/to/pivot_avg_heatmap_compact_clean.html
```

Linux：

```bash
xdg-open /abs/path/to/pivot_avg_heatmap_compact_clean.html
```

Windows：

```powershell
Start-Process "C:\abs\path\to\pivot_avg_heatmap_compact_clean.html"
```

## 简易洞察（quick-insight）

简易洞察会基于已落盘的 `reviews.csv` 生成 HTML 透视表（avg_rating 热力表 + count 表）。这是离线分析能力，抓取 `run` 阶段不依赖该依赖集。

安装依赖：

```bash
python3 -m pip install -r requirements-insights.txt
```

运行：

```bash
PYTHONPATH=src python3 -m amazon_review_insight quick-insight --reviews-csv outputs/<run_id>/reviews.csv
```

## 部署到 OpenClaw workspace

```bash
mkdir -p ~/.openclaw/workspace
cp -R /Users/philipclaw/Downloads/TraeSolo/PilatesProject/amazon-review-insight ~/.openclaw/workspace/amazon-review-insight
cd ~/.openclaw/workspace/amazon-review-insight
```

## 常见报错

- `cd: no such file or directory`：说明目录还没复制到 `~/.openclaw/workspace/`，需要先执行上面的复制步骤。
- `ERROR: Could not open requirements file`：通常是因为你不在项目目录内（cd 失败导致仍在 `~`），请先 `cd` 到 `amazon-review-insight/` 再安装依赖。
- `No module named playwright`：先运行 `python3 -m pip install -r requirements.txt` 再运行 `python3 -m playwright install chromium`。
- 不要把 URL 放在反引号里（\`...\`）。反引号会触发命令替换，导致 URL 被当成命令执行。
- 如果抓取结果为 0 条，会在输出目录额外生成 `page_when_no_reviews.html/.png/.txt` 用于排查。
- 另外会生成 `page_when_no_reviews.signals.json`，包含是否命中 review DOM、是否出现“no customer reviews”等信号，便于快速判断原因。

## 离线复盘

如果你已经有上一次运行生成的 `reviews.csv`，可在不重新抓取的情况下复盘生成：

```bash
PYTHONPATH=src python3 -m amazon_review_insight analyze --reviews-csv outputs/<run_id>/reviews.csv
```

会在 `reviews.csv` 同目录生成：

- report_stats.md（Markdown 统计报告）
- reviews_enriched.csv（补全 attributes_json 与 attr_* 的增强版明细）
- attribute_stats.json（结构化统计）
- quality_notes.json（数据质量提示）

## 说明

- 抓取过程如遇登录/验证码，会打开浏览器并提示你完成验证，然后继续执行。
- 推荐输入商品详情页（/dp/<ASIN>）链接，Skill 会自动点击 “See more reviews” 进入完整评论列表页，再切换到 Most recent 并通过 “Show 10 more reviews/Next” 翻页抓取。
- 输出目录默认：`outputs/<UTC时间戳>/`
- V1 会自动翻页（Show 10 more reviews / Next）直到抓满 limit 或页面不再提供下一页。
