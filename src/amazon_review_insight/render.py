from typing import Any, Dict, List

from .schemas import Review


def render_report_markdown(insights: Dict[str, Any], reviews: List[Review]) -> str:
    meta = insights.get("meta", {})
    summary = insights.get("summary", {})
    highlights = insights.get("highlights", [])
    issues = insights.get("issues", [])
    variant = insights.get("variant_analysis", {})
    recs = insights.get("recommendations", [])

    lines: List[str] = []

    lines.append("# Amazon Review Insight Report")
    lines.append("")
    lines.append("## Executive Summary")
    lines.append("")
    lines.append(f"- marketplace: {meta.get('marketplace', '')}")
    lines.append(f"- asin: {meta.get('asin', '')}")
    lines.append(f"- requested: {meta.get('review_limit_requested', '')}")
    lines.append(f"- collected: {meta.get('review_count_collected', '')}")
    lines.append(f"- avg_rating: {summary.get('avg_rating', '')}")
    dr = summary.get("date_range", {}) or {}
    lines.append(f"- date_range: {dr.get('min', '')} ~ {dr.get('max', '')}")
    lines.append("")

    lines.append("## Rating Snapshot")
    lines.append("")
    hist = summary.get("rating_histogram", {}) or {}
    lines.append(f"- 5: {hist.get('5', 0)}")
    lines.append(f"- 4: {hist.get('4', 0)}")
    lines.append(f"- 3: {hist.get('3', 0)}")
    lines.append(f"- 2: {hist.get('2', 0)}")
    lines.append(f"- 1: {hist.get('1', 0)}")
    lines.append("")

    lines.append("## Positive Highlights (Top 5)")
    lines.append("")
    if not highlights:
        lines.append("- (none)")
    else:
        for h in highlights:
            lines.extend(_render_topic_block(h, is_issue=False))
    lines.append("")

    lines.append("## Negative Issues (Top 5)")
    lines.append("")
    if not issues:
        lines.append("- (none)")
    else:
        for it in issues:
            lines.extend(_render_topic_block(it, is_issue=True))
    lines.append("")

    lines.append("## Variant Insights")
    lines.append("")
    min_sample = variant.get("min_sample_size_for_callout", 5)
    lines.append(f"- min_sample_size_for_callout: {min_sample}")
    lines.append("")
    lines.append("### By Color")
    lines.append("")
    lines.extend(_render_variant_table(variant.get("by_color", []), key="color"))
    lines.append("")
    lines.append("### By Size")
    lines.append("")
    lines.extend(_render_variant_table(variant.get("by_size", []), key="size"))
    lines.append("")

    lines.append("## Next Actions (Recommendations)")
    lines.append("")
    if not recs:
        lines.append("- (none)")
    else:
        for r in recs:
            ev = r.get("evidence", {}) or {}
            lines.append(
                f"- [{r.get('priority', '')}] ({r.get('type', '')}) {r.get('action', '')} | impact: {r.get('expected_impact', '')} | evidence: {ev.get('topic', '')} (n={ev.get('count', '')}, share={ev.get('share', '')})"
            )
    lines.append("")

    lines.append("## Questions For Seller / Follow-ups")
    lines.append("")
    lines.append("- 是否近期更换了供应商或批次？若是，具体时间点与变更内容是什么？")
    lines.append("- 是否某些颜色/尺码的退货率或差评明显更高？是否有对应的工厂或面料差异？")
    lines.append("- 客户主要使用场景（瑜伽/普拉提/家用/医院防滑）是否与页面表达一致？")
    lines.append("")

    return "\n".join(lines)


def _render_topic_block(topic_item: Dict[str, Any], is_issue: bool) -> List[str]:
    topic = topic_item.get("topic", "")
    count = topic_item.get("count", 0)
    share = topic_item.get("share", 0.0)
    hist = topic_item.get("rating_histogram", {}) or {}
    kws = topic_item.get("top_keywords", []) or []
    quotes = topic_item.get("evidence_quotes", []) or []
    sev = topic_item.get("severity", "") if is_issue else ""

    out: List[str] = []
    header = f"- {topic}"
    if sev:
        header = f"- [{sev}] {topic}"
    out.append(header)
    out.append(f"  - count: {count}, share: {share}")
    out.append(f"  - rating_histogram: {hist}")
    if kws:
        out.append(f"  - keywords: {', '.join(kws)}")
    if quotes:
        out.append("  - evidence_quotes:")
        for q in quotes:
            out.append(f"    - {q}")
    return out


def _render_variant_table(rows: List[Dict[str, Any]], key: str) -> List[str]:
    out: List[str] = []
    if not rows:
        out.append("- (none)")
        return out

    out.append("| variant | count | avg_rating | low_star_share | note |")
    out.append("|---|---:|---:|---:|---|")
    for r in rows[:15]:
        v = r.get(key, "")
        out.append(
            f"| {v} | {r.get('count', 0)} | {r.get('avg_rating', 0.0)} | {r.get('low_star_share', 0.0)} | {r.get('note', '')} |"
        )
    return out

