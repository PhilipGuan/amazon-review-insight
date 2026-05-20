import math
import re
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Tuple

from .schemas import Review
from .recommender import build_recommendations


_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "but",
    "by",
    "for",
    "from",
    "has",
    "have",
    "i",
    "in",
    "is",
    "it",
    "its",
    "of",
    "on",
    "or",
    "that",
    "the",
    "this",
    "to",
    "was",
    "were",
    "with",
    "you",
    "your",
    "my",
    "we",
    "they",
    "them",
    "very",
    "not",
    "so",
    "too",
}


_TOPIC_RULES = [
    ("Size / Fit", ["size", "fit", "small", "large", "tight", "loose", "sizing"]),
    ("Grip / Non-slip", ["grip", "non-slip", "nonslip", "sticky", "slip", "skid"]),
    ("Comfort", ["comfort", "comfortable", "soft", "breathable", "cozy"]),
    ("Durability", ["durable", "durability", "hole", "thin", "thick", "tear", "ripped", "wear"]),
    ("Material / Quality", ["quality", "material", "cotton", "silicone", "fabric", "elastic"]),
    ("Color / Look", ["color", "colour", "looks", "design", "pretty", "cute"]),
    ("Wash / Care", ["wash", "washing", "laundry", "shrink", "shrunk"]),
    ("Smell", ["smell", "odor", "odour"]),
    ("Packaging", ["packaging", "package", "packed", "box"]),
]


def _tokenize(text: str) -> List[str]:
    tokens = re.findall(r"[\w']+", text.lower(), flags=re.UNICODE)
    out: List[str] = []
    for t in tokens:
        if len(t) <= 2:
            continue
        if t in _STOPWORDS:
            continue
        if t.isdigit():
            continue
        out.append(t)
    return out


def _rating_bucket(r: float) -> int:
    if r <= 0:
        return 0
    return int(round(r))


def _histogram(reviews: Iterable[Review]) -> Dict[str, int]:
    h = {str(i): 0 for i in range(1, 6)}
    for r in reviews:
        b = _rating_bucket(r.rating)
        if 1 <= b <= 5:
            h[str(b)] += 1
    return h


def _avg_rating(reviews: List[Review]) -> float:
    xs = [r.rating for r in reviews if r.rating > 0]
    if not xs:
        return 0.0
    return round(sum(xs) / len(xs), 2)


def _review_text(r: Review) -> str:
    t = " ".join([r.title or "", r.body or "", r.raw_excerpt or ""]).strip()
    return t


def _assign_topics(reviews: List[Review]) -> Dict[str, List[Review]]:
    buckets: Dict[str, List[Review]] = defaultdict(list)
    for r in reviews:
        text = _review_text(r).lower()
        matched = False
        for topic, kws in _TOPIC_RULES:
            for kw in kws:
                if kw in text:
                    buckets[topic].append(r)
                    matched = True
                    break
        if not matched:
            buckets["Other"].append(r)
    return buckets


def _topic_keywords(reviews: List[Review], top_k: int = 8) -> List[str]:
    c = Counter()
    for r in reviews:
        c.update(_tokenize(_review_text(r)))
    return [w for w, _ in c.most_common(top_k)]


def _share(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(count / total, 4)


def _select_quotes(reviews: List[Review], evidence_per_topic: int, prefer_high: bool) -> List[str]:
    ordered = sorted(
        reviews,
        key=lambda r: (-(r.rating or 0.0) if prefer_high else (r.rating or 0.0)),
    )
    out: List[str] = []
    for r in ordered:
        q = (r.body or r.raw_excerpt or r.title or "").strip()
        if not q:
            continue
        if len(q) > 260:
            q = q[:257] + "..."
        out.append(q)
        if len(out) >= evidence_per_topic:
            break
    return out


def _severity(neg_count: int, neg_share: float) -> str:
    if neg_count >= 10 or neg_share >= 0.15:
        return "P0"
    if neg_count >= 5 or neg_share >= 0.08:
        return "P1"
    return "P2"


def _low_star_share(reviews: List[Review]) -> float:
    if not reviews:
        return 0.0
    low = 0
    for r in reviews:
        if r.rating <= 2:
            low += 1
    return round(low / len(reviews), 4)


def _variant_stats(reviews: List[Review], key: str) -> List[Dict[str, Any]]:
    groups: Dict[str, List[Review]] = defaultdict(list)
    for r in reviews:
        v = getattr(r, key) or ""
        v = v.strip()
        if not v:
            continue
        if len(v) > 60:
            v = v[:57] + "..."
        groups[v].append(r)
    out: List[Dict[str, Any]] = []
    for v, rs in groups.items():
        out.append(
            {
                key.replace("variant_", ""): v,
                "count": len(rs),
                "avg_rating": _avg_rating(rs),
                "low_star_share": _low_star_share(rs),
            }
        )
    out.sort(key=lambda x: (-x["count"], x["avg_rating"]))
    return out


def build_insights(reviews: List[Review], meta: Dict[str, Any], evidence_per_topic: int) -> Dict[str, Any]:
    total = len(reviews)
    rating_hist = _histogram(reviews)
    summary = {
        "avg_rating": _avg_rating(reviews),
        "rating_histogram": rating_hist,
        "date_range": {
            "min": next((r.review_date for r in reversed(reviews) if r.review_date), ""),
            "max": next((r.review_date for r in reviews if r.review_date), ""),
        },
    }

    pos_reviews = [r for r in reviews if r.rating >= 4]
    neg_reviews = [r for r in reviews if 0 < r.rating <= 2]

    pos_topics = _assign_topics(pos_reviews)
    neg_topics = _assign_topics(neg_reviews)

    highlights: List[Dict[str, Any]] = []
    for topic, rs in pos_topics.items():
        if topic == "Other":
            continue
        highlights.append(
            {
                "topic": topic,
                "sentiment": "positive",
                "count": len(rs),
                "share": _share(len(rs), max(total, 1)),
                "rating_histogram": _histogram(rs),
                "top_keywords": _topic_keywords(rs),
                "evidence_quotes": _select_quotes(rs, evidence_per_topic, prefer_high=True),
            }
        )
    highlights.sort(key=lambda x: (-x["count"], -x["share"]))

    issues: List[Dict[str, Any]] = []
    for topic, rs in neg_topics.items():
        if topic == "Other":
            continue
        share = _share(len(rs), max(total, 1))
        issues.append(
            {
                "topic": topic,
                "sentiment": "negative",
                "severity": _severity(len(rs), share),
                "count": len(rs),
                "share": share,
                "rating_histogram": _histogram(rs),
                "top_keywords": _topic_keywords(rs),
                "evidence_quotes": _select_quotes(rs, evidence_per_topic, prefer_high=False),
            }
        )
    issues.sort(key=lambda x: (x["severity"], -x["count"], -x["share"]))

    min_sample = 5
    by_color = _variant_stats(reviews, "variant_color")
    by_size = _variant_stats(reviews, "variant_size")
    for row in by_color:
        c = row["count"]
        if c >= min_sample and row["low_star_share"] >= 0.25:
            row["note"] = "low_star_share_high"
        elif c >= min_sample and row["avg_rating"] >= 4.6:
            row["note"] = "high_satisfaction"
        else:
            row["note"] = ""
    for row in by_size:
        c = row["count"]
        if c >= min_sample and row["low_star_share"] >= 0.25:
            row["note"] = "low_star_share_high"
        elif c >= min_sample and row["avg_rating"] >= 4.6:
            row["note"] = "high_satisfaction"
        else:
            row["note"] = ""

    top_highlights = highlights[:5]
    top_issues = issues[:5]
    insights = {
        "meta": meta,
        "summary": summary,
        "highlights": top_highlights,
        "issues": top_issues,
        "variant_analysis": {
            "by_color": by_color,
            "by_size": by_size,
            "min_sample_size_for_callout": min_sample,
        },
        "recommendations": build_recommendations(top_issues),
    }

    return insights
