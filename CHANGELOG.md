# Changelog

## 0.1.17

- 体验优化：run 不再交互询问是否生成 quick-insight，改为始终输出 NEXT_INSTALL_INSIGHTS / NEXT_QUICK_INSIGHT 指引，避免新用户误触发“Y 后提示缺依赖”的割裂体验

## 0.1.16

- 新增一键安装脚本：scripts/install.sh（macOS/Linux）与 scripts/install.ps1（Windows），自动创建 .venv 并安装依赖与 chromium
- 新增 NEXT_* 终端引导：run 结束输出可复制命令块（打开输出目录/打开 HTML/安装 insights/离线分析/洞察）
- 增强验证码/登录接管提示：编号步骤 + RESUMED 提示，降低新用户卡住概率
- 输出可读性：NEXT_* 关键行按块分隔并增加空行，降低“信息过密”导致的误复制概率

## 0.1.15

- 抓取一致性：无论输入产品页/评论页 URL，抓取前都会强制回到 reviews 首页并确保 sortBy=recent + filterByStar=all_stars + pageNumber=1；验证码/登录接管后也会恢复该状态再继续

## 0.1.14

- 新增 ags↔main 桥接：run 结束后写入共享信箱 latest_run.json（绝对路径），ags 可通过 quick-insight-latest 直接生成最新抓取的 HTML 洞察（无需手动复制 reviews.csv 路径）

## 0.1.13

- 抓取修复：variant_size/variant_color 从 attributes_raw 解析更健壮，支持无分隔粘连与多组值（如 3XL/XXL），避免误解析成单字符

## 0.1.12

- 新增 quick-insight：基于已落盘的 reviews.csv 生成简易版透视表洞察（avg_rating 热力表 + count 表）并输出 HTML
- run 结束后新增可选提示：用户确认后自动触发 quick-insight（不影响抓取阶段性能）

## 0.1.11

- 抓取提速：评论采集改为单次 evaluate 批量抽取（_collect_reviews_from_page_fast），减少 Playwright 跨进程 DOM 调用次数，降低每页 collect_dt

## 0.1.10

- 性能优化：stabilize 不再每次滚动到页底/回顶；减少重复 stabilize 调用
- 性能定位：分页输出拆分 collect_dt / move_dt / stabilize_dt，定位慢点更直接

## 0.1.9

- 性能定位与可观测性：run 一开始立即打印 out_dir（run_id），分页循环输出 page/collected/url 与翻页耗时，避免终端静止
- 分页健壮性：点击 Show 10 more reviews 支持“追加加载”场景，改用 review count/末条 id 判断进度，避免误判无进度导致卡住

## 0.1.8

- 抓取提速：run 阶段只抓取最小必要的 attributes_raw（format-strip），不在抓取阶段扫描更多 DOM/不生成 attr_*；属性解析与 attr_* 展开延后到 analyze 生成 reviews_enriched.csv
- 稳定提速：_stabilize_reviews_dom 从 networkidle 改为 domcontentloaded + review selector ready，降低长等待

## 0.1.7

- 保留 run 默认仅抓取（reviews.csv + fetch_meta.json），不默认触发分析
- 回退抓取提速改动到 0.1.4 的稳定渲染版本（不再阻断样式/字体等资源），避免页面渲染异常

## 0.1.6

- run 默认仅抓取并落盘 reviews.csv 与 fetch_meta.json；统计分析需显式运行 analyze
- 抓取提速：阻断图片/字体/样式等资源加载，减少 networkidle 等重等待并降低无必要滚动

## 0.1.5

- 新增 analyze 命令：基于已落盘的 reviews.csv 生成属性维度统计报告 report_stats.md 与 attribute_stats.json/quality_notes.json

## 0.1.4

- 性能优化：属性抽取改为按需扫描，优先使用 format-strip；只有在未解析出任何 Key: Value 时才扫描少量 span.a-size-base

## 0.1.3

- reviews.csv 增加 attributes_raw 与 attributes_json，并按本次运行出现的属性 key 动态展开 attr_<snake_case> 列（例如 attr_size/attr_color/attr_edition）
- 属性解析适配不同类目 SKU：从评论条目中抽取 Key: Value 形式的变体/配置属性，并回填 variant_size/variant_color（如存在）

## 0.1.2

- 增加筛选项强制逻辑：Sort by 设为 Most recent 后，确保 Filter by 为 All stars，再从第一页开始分页抓取
- 增加筛选与分页联动保护：切换 Sort/Filter 后强制回到第一页（避免 token/pageNumber 残留导致抓取偏移）

## 0.1.1

- 修复“Show 10 more reviews”在部分页面变体中 href 不包含 nextPageToken 的问题：当 href 不含分页参数时，改用 click 触发页面生成 token 并翻页
- 增强分页状态机：以 href/goto 为主，同时使用 pageNumber/nextPageToken/review_id 集合做进度校验，失败即落盘诊断证据
- 修复 reviews.csv 记录行被换行污染导致“行数看似足够但真实记录不足”的问题：写入前对字符串字段做单行化
- 增加分页诊断 signals 输出：包含候选分页 selector 的 count/href/disabled/text 以及 pageNumber/nextPageToken/sortBy
