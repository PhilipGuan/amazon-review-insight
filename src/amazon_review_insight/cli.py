import argparse
import json
import os
import sys
from datetime import datetime, timezone

from .analyzer import analyze_reviews_csv, build_quick_pivot_html
from .schemas import write_reviews_csv


def _positive_int(value: str) -> int:
    v = int(value)
    if v <= 0:
        raise argparse.ArgumentTypeError("limit must be a positive integer")
    return v


def _default_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _is_yes(s: str) -> bool:
    t = (s or "").strip().lower()
    if not t:
        return False
    t = t.replace(".", "").replace("!", "").replace("?", "").replace("。", "").replace("！", "").replace("？", "")
    return t in {"y", "yes", "true", "1", "ok", "okay", "sure", "是", "好", "可以", "行", "对"}


def _shared_mailbox_dir() -> str:
    override = (os.environ.get("AMAZON_REVIEW_INSIGHT_SHARED_DIR") or "").strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.expanduser("~/.openclaw/shared/amazon-review-insight")


def _shared_latest_run_path() -> str:
    return os.path.join(_shared_mailbox_dir(), "latest_run.json")


def _write_shared_latest_run(record: dict) -> str:
    d = _shared_mailbox_dir()
    os.makedirs(d, exist_ok=True)
    target = _shared_latest_run_path()
    tmp = f"{target}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    os.replace(tmp, target)
    return target


def _read_shared_latest_run() -> dict:
    p = _shared_latest_run_path()
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f) or {}


def _open_cmd(path: str) -> str:
    p = os.path.abspath(path)
    if os.name == "nt":
        return f"Start-Process {json.dumps(p)}"
    if sys.platform.startswith("darwin"):
        return f"open {json.dumps(p)}"
    return f"xdg-open {json.dumps(p)}"


def run_command(args: argparse.Namespace) -> int:
    from .fetcher import fetch_recent_reviews

    run_id = args.run_id or _default_run_id()
    out_dir = args.out_dir or os.path.join("outputs", run_id)
    os.makedirs(out_dir, exist_ok=True)
    print(out_dir, flush=True)
    print(f"RUN_URL={args.url}")
    print(f"RUN_LIMIT={int(args.limit)}")

    reviews, meta = fetch_recent_reviews(
        product_url=args.url,
        review_limit=args.limit,
        headless=args.headless,
        debug_dir=out_dir,
    )

    reviews_csv_path = os.path.join(out_dir, "reviews.csv")
    meta_json_path = os.path.join(out_dir, "fetch_meta.json")

    write_reviews_csv(reviews_csv_path, reviews)
    with open(meta_json_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    shared_path = _write_shared_latest_run(
        {
            "run_id": run_id,
            "created_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "product_url": args.url,
            "review_limit": int(args.limit),
            "out_dir": os.path.abspath(out_dir),
            "reviews_csv": os.path.abspath(reviews_csv_path),
            "fetch_meta_json": os.path.abspath(meta_json_path),
        }
    )

    print(f"reviews={reviews_csv_path}")
    print(f"meta={meta_json_path}")
    print(f"shared_latest={shared_path}")
    print("")
    print(f"OUT_DIR={os.path.abspath(out_dir)}")
    print(f"REVIEWS={os.path.abspath(reviews_csv_path)}")
    print(f"META={os.path.abspath(meta_json_path)}")
    print("----- NEXT -----")
    print("")
    print(f"NEXT_OPEN_DIR={_open_cmd(out_dir)}")
    print("")
    print(f"NEXT_ANALYZE=PYTHONPATH=src python3 -m amazon_review_insight analyze --reviews-csv {reviews_csv_path}")
    print("")
    print(f"NEXT_QUICK_INSIGHT=PYTHONPATH=src python3 -m amazon_review_insight quick-insight --reviews-csv {reviews_csv_path}")
    print("")
    print("NEXT_QUICK_INSIGHT_LATEST=PYTHONPATH=src python3 -m amazon_review_insight quick-insight-latest")
    print("")
    print("Will you allow me to do a quick data insight? Y/N", flush=True)
    try:
        answer = input().strip()
    except EOFError:
        answer = ""
    if _is_yes(answer):
        html_path, warnings = build_quick_pivot_html(
            reviews_csv_path=reviews_csv_path,
            out_dir=out_dir,
        )
        if not html_path:
            print("quick_insight=skipped reason=missing_dependencies")
            print("install=python3 -m pip install -r requirements-insights.txt")
            print("")
            print("NEXT_INSTALL_INSIGHTS=python3 -m pip install -r requirements-insights.txt")
        else:
            for w in warnings:
                print(f"quick_insight_warning={w}")
            print(f"quick_insight={html_path}")
            print(f"HTML={os.path.abspath(html_path)}")
            print("")
            print(f"NEXT_OPEN_HTML={_open_cmd(html_path)}")
    return 0


def analyze_command(args: argparse.Namespace) -> int:
    in_path = args.reviews_csv
    out_dir = args.out_dir or os.path.dirname(os.path.abspath(in_path))
    report_path, stats_path, quality_path = analyze_reviews_csv(
        reviews_csv_path=in_path,
        out_dir=out_dir,
        min_sample_size_for_callout=args.min_sample_size_for_callout,
    )

    print(out_dir)
    print(f"report={report_path}")
    print(f"enriched={os.path.join(out_dir, 'reviews_enriched.csv')}")
    print(f"stats={stats_path}")
    print(f"quality={quality_path}")
    return 0


def quick_insight_command(args: argparse.Namespace) -> int:
    in_path = args.reviews_csv
    out_dir = args.out_dir or os.path.dirname(os.path.abspath(in_path))
    html_path, warnings = build_quick_pivot_html(
        reviews_csv_path=in_path,
        out_dir=out_dir,
        row_key_candidate=args.row_key_candidate,
        col_key_candidate=args.col_key_candidate,
        top_n_rows=args.top_n_rows,
        top_n_cols=args.top_n_cols,
        filename=args.filename,
    )
    print(out_dir)
    if not html_path:
        print("quick_insight=skipped reason=missing_dependencies")
        print("install=python3 -m pip install -r requirements-insights.txt")
        return 0
    for w in warnings:
        print(f"quick_insight_warning={w}")
    print(f"quick_insight={html_path}")
    print(f"open=open {os.path.abspath(html_path)}")
    return 0


def quick_insight_latest_command(args: argparse.Namespace) -> int:
    try:
        record = _read_shared_latest_run()
    except Exception:
        print("quick_insight_latest=missing_shared_state")
        print("hint=run a scrape in main first (amazon_review_insight run ...)")
        return 0

    in_path = str(record.get("reviews_csv") or "").strip()
    out_dir = str(record.get("out_dir") or "").strip()
    if not in_path or not out_dir or not os.path.exists(in_path):
        print("quick_insight_latest=invalid_shared_state")
        print(f"shared_latest={_shared_latest_run_path()}")
        return 0

    html_path, warnings = build_quick_pivot_html(
        reviews_csv_path=in_path,
        out_dir=out_dir,
        row_key_candidate=args.row_key_candidate,
        col_key_candidate=args.col_key_candidate,
        top_n_rows=args.top_n_rows,
        top_n_cols=args.top_n_cols,
        filename=args.filename,
    )
    print(out_dir)
    if not html_path:
        print("quick_insight=skipped reason=missing_dependencies")
        print("install=python3 -m pip install -r requirements-insights.txt")
        return 0
    for w in warnings:
        print(f"quick_insight_warning={w}")
    print(f"quick_insight={html_path}")
    print(f"open=open {os.path.abspath(html_path)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="amazon_review_insight")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run")
    run.add_argument("--url", required=True)
    run.add_argument("--limit", type=_positive_int, default=100)
    run.add_argument("--out-dir", default=None)
    run.add_argument("--run-id", default=None)

    headless_group = run.add_mutually_exclusive_group()
    headless_group.add_argument("--headless", action="store_true", default=False)
    headless_group.add_argument("--no-headless", action="store_false", dest="headless")

    run.set_defaults(func=run_command)

    analyze = sub.add_parser("analyze")
    analyze.add_argument("--reviews-csv", required=True)
    analyze.add_argument("--out-dir", default=None)
    analyze.add_argument("--min-sample-size-for-callout", type=_positive_int, default=5)
    analyze.set_defaults(func=analyze_command)

    quick = sub.add_parser("quick-insight")
    quick.add_argument("--reviews-csv", required=True)
    quick.add_argument("--out-dir", default=None)
    quick.add_argument("--row-key-candidate", default="size")
    quick.add_argument("--col-key-candidate", default="color")
    quick.add_argument("--top-n-rows", type=_positive_int, default=30)
    quick.add_argument("--top-n-cols", type=_positive_int, default=12)
    quick.add_argument("--filename", default="pivot_avg_heatmap_compact_clean.html")
    quick.set_defaults(func=quick_insight_command)

    quick_latest = sub.add_parser("quick-insight-latest")
    quick_latest.add_argument("--row-key-candidate", default="size")
    quick_latest.add_argument("--col-key-candidate", default="color")
    quick_latest.add_argument("--top-n-rows", type=_positive_int, default=30)
    quick_latest.add_argument("--top-n-cols", type=_positive_int, default=12)
    quick_latest.add_argument("--filename", default="pivot_avg_heatmap_compact_clean.html")
    quick_latest.set_defaults(func=quick_insight_latest_command)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    code = args.func(args)
    raise SystemExit(code)
