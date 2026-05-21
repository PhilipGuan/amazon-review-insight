---
name: amazon-review-insight
description: 输入 Amazon 商品链接（amazon.ae / amazon.com）与 review_limit，自动抓取最近 N 条评论（Most recent），落盘 reviews.csv 与 fetch_meta.json；需要统计分析时可运行 analyze 基于 reviews.csv 生成 report_stats.md 等产物。
allowed-tools: Bash(python3:*), Bash(pip:*), Bash(node:*), Bash(npx:*)
---

# Amazon Review Insight（V1）

## 功能

- 输入商品链接与 review_limit（默认 100，正整数）
- 自动打开评论页并按时间倒序抓取最近 N 条评论
- 遇到登录/验证码时提示用户在打开的浏览器窗口完成验证后继续
- 输出：
  - reviews.csv
  - fetch_meta.json
  - （可选）抓取结束后询问是否生成 quick-insight，用户确认后输出 HTML 透视表

## 使用

安装依赖：

```bash
cd amazon-review-insight
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
```

可选：安装简易洞察（quick-insight）依赖（只在离线分析/洞察时需要，抓取 run 不依赖）：

```bash
cd amazon-review-insight
python3 -m pip install -r requirements-insights.txt
```

运行：

```bash
cd amazon-review-insight
PYTHONPATH=src python3 -m amazon_review_insight run --url "<amazon_product_url>" --limit 100
```

注意：

- 不要把 URL 放在反引号里（`...`），否则会触发命令替换导致执行失败。
- run 结束后会提示 `Will you allow me to do a quick data insight? Y/N`。输入 `Y/YES/是` 会生成 HTML，并打印 `open ...html` 命令用于打开。

离线分析（基于已落盘的 reviews.csv 生成属性维度统计）：

```bash
cd amazon-review-insight
PYTHONPATH=src python3 -m amazon_review_insight analyze --reviews-csv outputs/<run_id>/reviews.csv
```

简易洞察（输出 avg_rating 热力透视表 + count 表到 HTML）：

```bash
cd amazon-review-insight
PYTHONPATH=src python3 -m amazon_review_insight quick-insight --reviews-csv outputs/<run_id>/reviews.csv
```

简易洞察（读取 main 写入的共享 latest_run.json，生成“最新一次抓取”的 HTML，无需复制 reviews.csv 路径）：

```bash
cd amazon-review-insight
PYTHONPATH=src python3 -m amazon_review_insight quick-insight-latest
```

可选参数：

```bash
PYTHONPATH=src python3 -m amazon_review_insight run --url "<amazon_product_url>" --limit 200 --out-dir outputs/custom_run --headless
```

## 产物

默认落盘到：

`amazon-review-insight/outputs/<UTC时间戳>/`

其中包含：

- reviews.csv
- fetch_meta.json
