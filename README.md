# amazon-review-insight

输入 Amazon 商品链接（amazon.ae / amazon.com）抓取最近 N 条评论（默认 100），输出：

- reviews.csv（结构化评论明细）
- fetch_meta.json（抓取元信息）

## Quickstart

```bash
cd amazon-review-insight
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
PYTHONPATH=src python3 -m amazon_review_insight run --url "<amazon_product_url>" --limit 100
```

运行结束后会提示 `Will you allow me to do a quick data insight? Y/N`。输入 `Y/YES/是` 后会生成 HTML，并输出一行 `open ...html` 命令用于打开。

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

读取共享最新抓取（main 写入 latest_run.json），无需复制 reviews.csv 路径：

```bash
PYTHONPATH=src python3 -m amazon_review_insight quick-insight-latest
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
