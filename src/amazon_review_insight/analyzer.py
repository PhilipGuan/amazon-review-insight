import csv
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

from dateutil import parser as date_parser


def _safe_float(v: Any) -> float:
    try:
        return float(v)
    except Exception:
        return 0.0


def _parse_date(s: str) -> Optional[datetime]:
    if not s:
        return None
    try:
        return date_parser.parse(s, fuzzy=True)
    except Exception:
        return None


def _snake_case(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    s = re.sub(r"_+", "_", s)
    return s.strip("_")


def _parse_attributes_raw(text: str) -> Dict[str, str]:
    t = (text or "").replace("|", " ")
    t = t.replace("Verified Purchase", " ")
    t = " ".join(t.split())
    if not t or ":" not in t:
        return {}

    attrs: Dict[str, str] = {}
    pattern = re.compile(
        r"([A-Za-z][A-Za-z0-9 ]{0,40}):\s*([^:]+?)(?=\s+[A-Za-z][A-Za-z0-9 ]{0,40}:\s*|$)"
    )
    for m in pattern.finditer(t):
        key = _snake_case(m.group(1))
        value = (m.group(2) or "").strip().strip(" ,;")
        if not key or not value:
            continue
        attrs[key] = value

    for k in list(attrs.keys()):
        if k.endswith("_configuration") and k != "configuration" and "configuration" not in attrs:
            prefix = k[: -len("_configuration")].replace("_", " ").strip()
            if prefix:
                edition = attrs.get("edition", "").strip()
                attrs["edition"] = f"{edition} {prefix}".strip() if edition else prefix
            attrs["configuration"] = attrs.pop(k)

    size_val = attrs.get("size", "")
    if size_val and ("color:" in size_val.lower() or "colour:" in size_val.lower()):
        m2 = re.match(
            r"^(?P<size>xs|s|m|l|xl|xxl|xxxl)\s*(?:color|colour):\s*(?P<color>.+)$",
            size_val.strip(),
            flags=re.I,
        )
        if m2:
            attrs["size"] = m2.group("size").upper()
            attrs["color"] = m2.group("color").strip()

    return attrs


def _iter_rows(path: str) -> Iterable[Dict[str, str]]:
    with open(path, "r", encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            yield row


@dataclass
class Summary:
    n: int
    avg_rating: float
    rating_histogram: Dict[str, int]
    low_star_share: float
    date_min: str
    date_max: str


def _calc_summary(rows: List[Dict[str, str]]) -> Summary:
    hist: Dict[str, int] = {str(i): 0 for i in range(1, 6)}
    ratings: List[float] = []
    low = 0
    dmin: Optional[datetime] = None
    dmax: Optional[datetime] = None

    for row in rows:
        r = _safe_float(row.get("rating"))
        if r > 0:
            ratings.append(r)
            k = str(int(round(r)))
            if k in hist:
                hist[k] += 1
            if r <= 2:
                low += 1
        dt = _parse_date(row.get("review_date", "") or "")
        if dt:
            dmin = dt if (dmin is None or dt < dmin) else dmin
            dmax = dt if (dmax is None or dt > dmax) else dmax

    n = len(rows)
    avg = (sum(ratings) / len(ratings)) if ratings else 0.0
    low_share = (low / len(ratings)) if ratings else 0.0
    date_min = dmin.date().isoformat() if dmin else ""
    date_max = dmax.date().isoformat() if dmax else ""
    return Summary(n=n, avg_rating=avg, rating_histogram=hist, low_star_share=low_share, date_min=date_min, date_max=date_max)


def _derive_attr_map(row: Dict[str, str]) -> Dict[str, str]:
    m = _parse_attributes_raw(row.get("attributes_raw", "") or "")
    if not m:
        try:
            j = row.get("attributes_json", "") or ""
            if j:
                loaded = json.loads(j) or {}
                for k, v in loaded.items():
                    kk = _snake_case(str(k))
                    vv = str(v).strip()
                    if kk and vv:
                        m[kk] = vv
        except Exception:
            pass

    if "size" not in m:
        vv = (row.get("variant_size") or "").strip()
        if vv:
            m["size"] = vv

    if "color" not in m:
        vv = (row.get("variant_color") or "").strip()
        if vv:
            m["color"] = vv

    return m


def _collect_attr_keys(rows: List[Dict[str, str]]) -> List[str]:
    keys = set()
    for row in rows:
        for k in _derive_attr_map(row).keys():
            keys.add(k)
    return sorted(keys)


def _rating_histogram_for_group(ratings: List[float]) -> Dict[str, int]:
    hist: Dict[str, int] = {str(i): 0 for i in range(1, 6)}
    for r in ratings:
        k = str(int(round(r)))
        if k in hist:
            hist[k] += 1
    return hist


def _is_suspicious_attr_key(k: str) -> bool:
    kl = (k or "").lower()
    if re.fullmatch(r"(xs|s|m|l|xl|xxl|xxxl)color", kl):
        return True
    if re.fullmatch(r"(xs|s|m|l|xl|xxl|xxxl)colour", kl):
        return True
    return False


def analyze_reviews_rows(
    rows: List[Dict[str, str]],
    min_sample_size_for_callout: int = 5,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    summary = _calc_summary(rows)
    attr_keys = _collect_attr_keys(rows)

    attributes_out: Dict[str, Any] = {}
    alerts: List[Dict[str, Any]] = []

    for key in attr_keys:
        by_value: Dict[str, List[float]] = {}
        for row in rows:
            attrs = _derive_attr_map(row)
            value = (attrs.get(key) or "").strip()
            if not value:
                continue
            r = _safe_float(row.get("rating"))
            by_value.setdefault(value, []).append(r)

        items: List[Dict[str, Any]] = []
        for value, ratings in by_value.items():
            cnt = len(ratings)
            avg = (sum(ratings) / cnt) if cnt else 0.0
            low = len([x for x in ratings if x <= 2])
            low_share = (low / cnt) if cnt else 0.0
            hist = _rating_histogram_for_group(ratings)
            item = {
                "value": value,
                "count": cnt,
                "avg_rating": avg,
                "low_star_share": low_share,
                "rating_histogram": hist,
            }
            items.append(item)
            if cnt >= min_sample_size_for_callout and low_share > 0:
                alerts.append(
                    {
                        "attribute": key,
                        "value": value,
                        "count": cnt,
                        "avg_rating": avg,
                        "low_star_share": low_share,
                        "rating_histogram": hist,
                    }
                )

        items.sort(key=lambda x: (-x["count"], x["avg_rating"]))
        attributes_out[key] = {"min_sample_size_for_callout": min_sample_size_for_callout, "values": items}

    alerts.sort(key=lambda x: (-x["low_star_share"], -x["count"]))

    suspicious_keys = [k for k in attr_keys if _is_suspicious_attr_key(k)]

    quality = {
        "min_sample_size_for_callout": min_sample_size_for_callout,
        "suspicious_attribute_keys": suspicious_keys,
    }

    stats = {
        "summary": {
            "n": summary.n,
            "avg_rating": summary.avg_rating,
            "rating_histogram": summary.rating_histogram,
            "low_star_share": summary.low_star_share,
            "date_range": {"min": summary.date_min, "max": summary.date_max},
        },
        "attributes": attributes_out,
        "alerts": alerts[:20],
    }
    return stats, quality


def render_report_stats_md(stats: Dict[str, Any]) -> str:
    s = stats.get("summary") or {}
    hist = s.get("rating_histogram") or {}
    date_range = s.get("date_range") or {}

    lines: List[str] = []
    lines.append("# Review Attribute Stats Report")
    lines.append("")
    lines.append("## Executive Summary")
    lines.append("")
    lines.append(f"- sample_size: {s.get('n', 0)}")
    lines.append(f"- avg_rating: {round(float(s.get('avg_rating') or 0.0), 3)}")
    lines.append(f"- low_star_share(<=2): {round(float(s.get('low_star_share') or 0.0), 3)}")
    lines.append(f"- date_range: {date_range.get('min','')} ~ {date_range.get('max','')}")
    lines.append("")
    lines.append("## Rating Distribution")
    lines.append("")
    lines.append("| stars | count |")
    lines.append("|---:|---:|")
    for k in ["5", "4", "3", "2", "1"]:
        lines.append(f"| {k} | {int(hist.get(k) or 0)} |")
    lines.append("")

    alerts = stats.get("alerts") or []
    lines.append("## Attribute Alerts (Top)")
    lines.append("")
    if not alerts:
        lines.append("- (none)")
        lines.append("")
    else:
        lines.append("| attribute | value | count | avg_rating | low_star_share |")
        lines.append("|---|---|---:|---:|---:|")
        for a in alerts[:10]:
            lines.append(
                f"| {a.get('attribute','')} | {a.get('value','')} | {a.get('count',0)} | {round(float(a.get('avg_rating') or 0.0),3)} | {round(float(a.get('low_star_share') or 0.0),3)} |"
            )
        lines.append("")

    attrs = stats.get("attributes") or {}
    lines.append("## Attribute Breakdown")
    lines.append("")
    if not attrs:
        lines.append("- (none)")
        lines.append("")
    else:
        for key in sorted(attrs.keys()):
            block = attrs[key] or {}
            values = block.get("values") or []
            lines.append(f"### attr_{key}")
            lines.append("")
            if not values:
                lines.append("- (none)")
                lines.append("")
                continue
            lines.append("| value | count | avg_rating | low_star_share | 5 | 4 | 3 | 2 | 1 |")
            lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
            for v in values[:15]:
                rh = v.get("rating_histogram") or {}
                lines.append(
                    f"| {v.get('value','')} | {v.get('count',0)} | {round(float(v.get('avg_rating') or 0.0),3)} | {round(float(v.get('low_star_share') or 0.0),3)} | {int(rh.get('5') or 0)} | {int(rh.get('4') or 0)} | {int(rh.get('3') or 0)} | {int(rh.get('2') or 0)} | {int(rh.get('1') or 0)} |"
                )
            lines.append("")
    return "\n".join(lines)


def analyze_reviews_csv(
    reviews_csv_path: str,
    out_dir: str,
    min_sample_size_for_callout: int = 5,
) -> Tuple[str, str, str]:
    rows = list(_iter_rows(reviews_csv_path))
    stats, quality = analyze_reviews_rows(rows, min_sample_size_for_callout=min_sample_size_for_callout)

    os.makedirs(out_dir, exist_ok=True)
    stats_path = os.path.join(out_dir, "attribute_stats.json")
    quality_path = os.path.join(out_dir, "quality_notes.json")
    report_path = os.path.join(out_dir, "report_stats.md")
    enriched_path = os.path.join(out_dir, "reviews_enriched.csv")

    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    with open(quality_path, "w", encoding="utf-8") as f:
        json.dump(quality, f, ensure_ascii=False, indent=2)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(render_report_stats_md(stats))

    _write_enriched_reviews_csv(rows, enriched_path)

    return report_path, stats_path, quality_path


def _write_enriched_reviews_csv(rows: List[Dict[str, str]], path: str) -> None:
    dynamic_cols_set = set()
    enriched_rows: List[Dict[str, Any]] = []

    for row in rows:
        attrs = _derive_attr_map(row)
        for k in attrs.keys():
            dynamic_cols_set.add(f"attr_{k}")
        out: Dict[str, Any] = dict(row)
        out["attributes_json"] = json.dumps(attrs, ensure_ascii=False)
        for k, v in attrs.items():
            out[f"attr_{k}"] = v
        enriched_rows.append(out)

    base_fields = []
    for k in (rows[0].keys() if rows else []):
        if k.startswith("attr_"):
            continue
        base_fields.append(k)
    if "attributes_json" not in base_fields:
        base_fields.append("attributes_json")

    fieldnames = base_fields + sorted(dynamic_cols_set)

    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in enriched_rows:
            w.writerow(row)


def build_quick_pivot_html(
    reviews_csv_path: str,
    out_dir: str,
    row_key_candidate: str = "size",
    col_key_candidate: str = "color",
    top_n_rows: int = 30,
    top_n_cols: int = 12,
    filename: str = "pivot_avg_heatmap_compact_clean.html",
) -> Tuple[Optional[str], List[str]]:
    warnings: List[str] = []
    try:
        import pandas as pd  # type: ignore
    except Exception as e:
        warnings.append(f"quick_insight_missing_dependency=pandas err={type(e).__name__}")
        return None, warnings

    os.makedirs(out_dir, exist_ok=True)
    rows = list(_iter_rows(reviews_csv_path))
    out_rows: List[Dict[str, Any]] = []

    for r in rows:
        attrs = _derive_attr_map(r)
        row_v = (attrs.get(row_key_candidate) or "").strip() or "Unknown"
        col_v = (attrs.get(col_key_candidate) or "").strip() or "Unknown"
        rating_raw = (r.get("rating") or "").strip()
        rating_val: Optional[float]
        try:
            rating_val = float(rating_raw) if rating_raw else None
        except Exception:
            rating_val = None
        out_rows.append(
            {
                "rating": rating_val,
                row_key_candidate: row_v,
                col_key_candidate: col_v,
            }
        )

    df = pd.DataFrame(out_rows)
    nuniq = {
        row_key_candidate: int(df[row_key_candidate].nunique(dropna=False)),
        col_key_candidate: int(df[col_key_candidate].nunique(dropna=False)),
    }
    if nuniq[row_key_candidate] >= nuniq[col_key_candidate]:
        row_key, col_key = row_key_candidate, col_key_candidate
    else:
        row_key, col_key = col_key_candidate, row_key_candidate

    def _bucket_top_n(series: Any, top_n: int) -> Any:
        cnt = series.value_counts(dropna=False)
        keep = set(cnt.head(top_n).index.tolist())
        return series.map(lambda v: v if v in keep else "Other")

    def _reorder_axis(values: List[str]) -> List[str]:
        base = [v for v in values if v not in ("Unknown", "Other")]
        tail = [v for v in ("Other", "Unknown") if v in values]
        return base + tail

    bucketed = df.copy()
    bucketed[row_key] = _bucket_top_n(bucketed[row_key], top_n_rows)
    bucketed[col_key] = _bucket_top_n(bucketed[col_key], top_n_cols)

    avg_pivot = pd.pivot_table(bucketed, index=row_key, columns=col_key, values="rating", aggfunc="mean")
    count_pivot = pd.crosstab(bucketed[row_key], bucketed[col_key])

    avg_pivot = avg_pivot.reindex(index=_reorder_axis(list(avg_pivot.index)))
    avg_pivot = avg_pivot.reindex(columns=_reorder_axis(list(avg_pivot.columns)))
    count_pivot = count_pivot.reindex(index=avg_pivot.index, columns=avg_pivot.columns, fill_value=0)

    css = """
<style>
:root {
  --pad-y: 3px;
  --pad-x: 6px;
  --font: 12px;
  --font-header: 11px;
  --header-max: 120px;
  --grid: #e5e7eb;
  --header-bg: #f9fafb;
}
body { font-family: -apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif; margin: 16px; color: #111; }
h1 { font-size: 16px; margin: 0 0 8px; }
.meta { color: #444; font-size: 12px; margin: 0 0 12px; }
.hint { color: #555; font-size: 12px; margin: 0 0 10px; }
.section { margin: 14px 0; }
.section-title { font-weight: 700; margin: 10px 0 8px; }
.table-wrap { overflow: auto; border: 1px solid var(--grid); border-radius: 10px; }
table { border-collapse: separate; border-spacing: 0; width: max-content; max-width: 100%; }
th, td {
  border-right: 1px solid var(--grid);
  border-bottom: 1px solid var(--grid);
  padding: var(--pad-y) var(--pad-x);
  text-align: right;
  font-size: var(--font);
  line-height: 1.15;
}
tr td:last-child, tr th:last-child { border-right: 0; }
th {
  position: sticky;
  top: 0;
  background: var(--header-bg);
  z-index: 3;
  font-weight: 600;
  font-size: var(--font-header);
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-word;
  max-width: var(--header-max);
}
th:first-child, td:first-child {
  text-align: left;
  position: sticky;
  left: 0;
  background: #fff;
  z-index: 4;
}
th:first-child { background: var(--header-bg); }
caption { caption-side: top; text-align: left; font-weight: 700; padding: 8px 6px; }
</style>
"""

    avg_html: str
    try:
        avg_styler = (
            avg_pivot.style.background_gradient(cmap="RdYlGn", axis=None, vmin=1.0, vmax=5.0)
            .format("{:.2f}")
            .set_caption(f"Avg rating heatmap ({row_key} × {col_key})")
        )
        avg_html = avg_styler.to_html()
    except Exception as e:
        warnings.append(f"quick_insight_styler_unavailable err={type(e).__name__}")
        avg_html = avg_pivot.to_html(border=0, float_format=lambda x: f"{x:.2f}")

    count_html = count_pivot.to_html(border=0)

    meta = (
        f"source={os.path.basename(reviews_csv_path)} rows={len(df)} "
        f"axes=row:{row_key}(nuniq={nuniq.get(row_key, 0)}) col:{col_key}(nuniq={nuniq.get(col_key, 0)}) "
        f"topN_rows={top_n_rows} topN_cols={top_n_cols} count_method=crosstab"
    )

    html = f"""<!doctype html>
<html>
<head><meta charset='utf-8'>
{css}
</head>
<body>
<h1>Pivot quick view</h1>
<div class='meta'>{meta}</div>
<div class='hint'>列头自动换行；可横向滚动；avg 用热力颜色（红低绿高），count 用纯数字。</div>

<div class='section'>
  <div class='table-wrap'>
    {avg_html}
  </div>
</div>

<div class='section'>
  <div class='section-title'>Counts (n) per cell</div>
  <div class='table-wrap'>
    {count_html}
  </div>
</div>

</body>
</html>"""

    out_path = os.path.join(out_dir, filename)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return out_path, warnings
