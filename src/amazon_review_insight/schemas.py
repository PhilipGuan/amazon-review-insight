import csv
import json
import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional


@dataclass
class Review:
    marketplace: str
    asin: str
    review_id: str
    review_date: str
    rating: float
    title: str
    body: str
    is_verified_purchase: bool
    variant_size: str
    variant_color: str
    reviewer_country: str
    raw_excerpt: str
    attributes_raw: str
    attributes: Dict[str, str]

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d.pop("attributes", None)
        return d


BASE_REVIEW_CSV_FIELDS = [
    "marketplace",
    "asin",
    "review_id",
    "review_date",
    "rating",
    "title",
    "body",
    "is_verified_purchase",
    "variant_size",
    "variant_color",
    "reviewer_country",
    "raw_excerpt",
    "attributes_raw",
    "attributes_json",
]


def _snake_case(s: str) -> str:
    s = s.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    s = re.sub(r"_+", "_", s)
    return s.strip("_")


def _normalize_cell(v: Any) -> Any:
    if isinstance(v, str):
        vv = v.replace("\r\n", "\n").replace("\r", "\n")
        vv = " ".join(vv.split())
        return vv
    return v


def write_reviews_csv(path: str, reviews: List[Review]) -> None:
    dynamic_cols_set = set()
    for r in reviews:
        for k in (r.attributes or {}).keys():
            sk = _snake_case(k)
            if sk:
                dynamic_cols_set.add(f"attr_{sk}")
    dynamic_cols = sorted(dynamic_cols_set)

    fieldnames = BASE_REVIEW_CSV_FIELDS + dynamic_cols

    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in reviews:
            row: Dict[str, Any] = r.to_dict()
            row["attributes_raw"] = r.attributes_raw or ""
            row["attributes_json"] = json.dumps(r.attributes or {}, ensure_ascii=False)
            for k, v in (r.attributes or {}).items():
                sk = _snake_case(k)
                if not sk:
                    continue
                row[f"attr_{sk}"] = v

            for k, v in list(row.items()):
                row[k] = _normalize_cell(v)
            w.writerow(row)


def write_insights_json(path: str, insights: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(insights, f, ensure_ascii=False, indent=2)


def read_reviews_csv(path: str) -> List[Review]:
    with open(path, "r", encoding="utf-8") as f:
        r = csv.DictReader(f)
        out: List[Review] = []
        for row in r:
            attributes_raw = row.get("attributes_raw", "") or ""
            attributes_json = row.get("attributes_json", "") or ""
            attributes: Dict[str, str] = {}
            if attributes_json:
                try:
                    attributes = json.loads(attributes_json) or {}
                except Exception:
                    attributes = {}
            out.append(
                Review(
                    marketplace=row.get("marketplace", ""),
                    asin=row.get("asin", ""),
                    review_id=row.get("review_id", ""),
                    review_date=row.get("review_date", ""),
                    rating=float(row.get("rating") or 0.0),
                    title=row.get("title", ""),
                    body=row.get("body", ""),
                    is_verified_purchase=(row.get("is_verified_purchase", "").lower() == "true"),
                    variant_size=row.get("variant_size", ""),
                    variant_color=row.get("variant_color", ""),
                    reviewer_country=row.get("reviewer_country", ""),
                    raw_excerpt=row.get("raw_excerpt", ""),
                    attributes_raw=attributes_raw,
                    attributes=attributes,
                )
            )
    return out


def safe_float(v: Optional[str]) -> float:
    try:
        return float(v) if v is not None else 0.0
    except Exception:
        return 0.0
