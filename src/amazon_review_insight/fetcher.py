import os
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlencode, urljoin, urlparse, urlunparse

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from .schemas import Review

_PAGINATION_SELECTORS = [
    'a:has-text("Show 10 more reviews")',
    'a[data-hook="cr-pagination-next-link"]',
    "ul.a-pagination li.a-last a",
    "li.a-last a",
    'a[aria-label="Next page"]',
]


@dataclass
class FetchMeta:
    product_url: str
    marketplace: str
    asin: str
    review_limit_requested: int
    review_count_collected: int
    sort_by: str
    run_timestamp_utc: str
    required_takeover: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _marketplace_from_url(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if host.endswith("amazon.ae"):
        return "ae"
    if host.endswith("amazon.com"):
        return "com"
    return ""


def _asin_from_url(url: str) -> str:
    patterns = [
        r"/dp/([A-Z0-9]{10})",
        r"/gp/product/([A-Z0-9]{10})",
        r"/product-reviews/([A-Z0-9]{10})",
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return ""


def _reviews_url(marketplace: str, asin: str) -> str:
    tld = "amazon.ae" if marketplace == "ae" else "amazon.com"
    return f"https://www.{tld}/product-reviews/{asin}?sortBy=recent"


def _reviews_url_with_page(marketplace: str, asin: str, page_number: int) -> str:
    tld = "amazon.ae" if marketplace == "ae" else "amazon.com"
    return f"https://www.{tld}/product-reviews/{asin}/ref=cm_cr_arp_d_paging_btm?sortBy=recent&pageNumber={page_number}"


def _looks_like_signin(url: str, content: str) -> bool:
    u = url.lower()
    if "/ap/signin" in u or "signin" in u:
        return True
    text = content.lower()
    if "sign in" in text and "create account" in text:
        return True
    if "enter mobile number or email" in text:
        return True
    return False


def _looks_like_captcha(url: str, content: str) -> bool:
    u = url.lower()
    if "captcha" in u:
        return True
    text = content.lower()
    if "robot check" in text:
        return True
    if "enter the characters you see below" in text:
        return True
    if "sorry, we just need to make sure you're not a robot" in text:
        return True
    return False


def _maybe_accept_cookies(page) -> None:
    candidates = [
        "#sp-cc-accept",
        'input#sp-cc-accept',
        'input[name="accept"]',
        'button:has-text("Accept Cookies")',
        'button:has-text("Accept")',
        'input[type="submit"][value="Accept"]',
    ]
    for sel in candidates:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0:
                loc.click(timeout=1000)
                page.wait_for_timeout(200)
                return
        except Exception:
            continue


def _write_debug_artifacts(page, debug_dir: Optional[str], prefix: str) -> List[str]:
    if not debug_dir:
        return []
    try:
        os.makedirs(debug_dir, exist_ok=True)
    except Exception:
        return []

    written: List[str] = []
    try:
        body_text = page.inner_text("body")
    except Exception:
        body_text = ""
    try:
        html_text = page.content()
    except Exception:
        html_text = ""
    signals = {
        "url": page.url,
        "title": "",
        "review_dom_count": 0,
        "has_review_hook_in_html": ('data-hook="review"' in html_text) if html_text else False,
        "has_review_date_hook_in_html": ('data-hook="review-date"' in html_text) if html_text else False,
        "has_no_reviews_message": ("no customer reviews" in body_text.lower()) if body_text else False,
        "looks_like_robot_check": ("robot check" in body_text.lower()) if body_text else False,
        "looks_like_signin": ("sign in" in body_text.lower() and "create account" in body_text.lower()) if body_text else False,
    }
    try:
        signals["title"] = page.title()
    except Exception:
        signals["title"] = ""
    try:
        signals["review_dom_count"] = page.locator('[data-hook="review"]').count()
    except Exception:
        signals["review_dom_count"] = 0

    if prefix.startswith("pagination_"):
        candidates: List[Dict[str, Any]] = []
        for sel in _PAGINATION_SELECTORS:
            item: Dict[str, Any] = {"selector": sel, "count": 0, "href": "", "aria_disabled": "", "text": ""}
            try:
                loc = page.locator(sel).first
                item["count"] = loc.count()
                if item["count"] > 0:
                    item["href"] = loc.get_attribute("href") or ""
                    item["aria_disabled"] = loc.get_attribute("aria-disabled") or ""
                    item["text"] = (loc.inner_text() or "").strip()
            except Exception:
                pass
            candidates.append(item)
        signals["pagination_candidates"] = candidates
        try:
            q = parse_qs(urlparse(page.url).query)
            signals["pageNumber"] = (q.get("pageNumber") or [""])[0]
            signals["nextPageToken"] = (q.get("nextPageToken") or [""])[0]
            signals["sortBy"] = (q.get("sortBy") or [""])[0]
            signals["filterByStar"] = (q.get("filterByStar") or [""])[0]
        except Exception:
            signals["pageNumber"] = ""
            signals["nextPageToken"] = ""
            signals["sortBy"] = ""
            signals["filterByStar"] = ""
    try:
        html_path = os.path.join(debug_dir, f"{prefix}.html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html_text)
        written.append(html_path)
    except Exception:
        pass

    try:
        png_path = os.path.join(debug_dir, f"{prefix}.png")
        page.screenshot(path=png_path, full_page=True)
        written.append(png_path)
    except Exception:
        pass

    try:
        meta_path = os.path.join(debug_dir, f"{prefix}.txt")
        with open(meta_path, "w", encoding="utf-8") as f:
            f.write(f"url={page.url}\n")
            f.write(f"title={page.title()}\n")
        written.append(meta_path)
    except Exception:
        pass


    try:
        signals_path = os.path.join(debug_dir, f"{prefix}.signals.json")
        import json

        with open(signals_path, "w", encoding="utf-8") as f:
            json.dump(signals, f, ensure_ascii=False, indent=2)
        written.append(signals_path)
    except Exception:
        pass
    return written


def _ensure_sort_by_recent(page) -> None:
    selectors = [
        ('select#sort-order-selector', "recent"),
        ('select[name="sortBy"]', "recent"),
        ('select[data-action="a-dropdown-select"]', "recent"),
    ]
    for sel, value in selectors:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0:
                try:
                    current = loc.input_value()
                except Exception:
                    current = ""
                if current == value:
                    return
                loc.select_option(value=value)
                page.wait_for_timeout(300)
                return
        except Exception:
            continue

    try:
        btn = page.locator('span.a-dropdown-prompt').first
        if btn.count() > 0:
            try:
                label = btn.inner_text().strip()
            except Exception:
                label = ""
            if label.lower() == "most recent":
                return
            btn.click(timeout=1500)
            opt = page.locator('a.a-dropdown-link:has-text("Most recent")').first
            if opt.count() > 0:
                opt.click(timeout=1500)
                page.wait_for_timeout(300)
                return
    except Exception:
        return


def _ensure_filter_all_stars(page) -> None:
    try:
        q = parse_qs(urlparse(page.url).query)
        current = (q.get("filterByStar") or [""])[0]
        if current in ("", "all_stars"):
            return
    except Exception:
        current = ""

    candidates = [
        'a[href*="filterByStar=all_stars"]',
        'a:has-text("All stars")',
        'span:has-text("All stars")',
    ]

    for sel in candidates:
        try:
            link = page.locator(sel).first
            if link.count() <= 0:
                continue
            href = link.get_attribute("href") or ""
            if href:
                page.goto(urljoin(page.url, href), wait_until="domcontentloaded")
                return
            link.click(timeout=3000)
            page.wait_for_timeout(300)
            return
        except Exception:
            continue


def _ensure_first_page(page, marketplace: str, asin: str) -> None:
    try:
        q = parse_qs(urlparse(page.url).query)
        page_number = (q.get("pageNumber") or [""])[0]
        token = (q.get("nextPageToken") or [""])[0]
        filter_by_star = (q.get("filterByStar") or [""])[0]
        sort_by = (q.get("sortBy") or [""])[0]
    except Exception:
        page_number, token, filter_by_star, sort_by = "", "", "", ""

    need_reset = False
    if token:
        need_reset = True
    if page_number and page_number != "1":
        need_reset = True
    if sort_by and sort_by != "recent":
        need_reset = True
    if filter_by_star != "all_stars":
        need_reset = True

    if not need_reset:
        return

    base = _reviews_url(marketplace, asin)
    params: Dict[str, str] = {"sortBy": "recent", "filterByStar": "all_stars", "pageNumber": "1"}
    url = urlunparse(urlparse(base)._replace(query=urlencode(params)))
    page.goto(url, wait_until="domcontentloaded")


def _prompt_takeover(reason: str) -> None:
    print("")
    print("ACTION REQUIRED:", reason)
    print("1) Switch to the opened browser window and complete login/captcha")
    print("2) Return to this terminal")
    print("3) Press Enter to continue")
    input()
    print("RESUMED: continuing scraping...", flush=True)


def _parse_rating(text: str) -> Optional[float]:
    m = re.search(r"(\d+(?:\.\d+)?)\s+out of\s+5\s+stars", text, flags=re.I)
    if not m:
        m = re.search(r"(\d+(?:\.\d+)?)\s+von\s+5\s+Sternen", text, flags=re.I)
    if not m:
        return None
    try:
        return float(m.group(1))
    except Exception:
        return None


def _parse_reviewed_in(text: str) -> Tuple[str, str]:
    m = re.search(r"Reviewed in\s+(.*?)\s+on\s+(.*)$", text, flags=re.I)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return "", ""


def _parse_variant(text: str) -> Tuple[str, str]:
    t = (text or "").replace("|", " | ")
    t = t.replace("Verified Purchase", " ")
    t = " ".join(t.split())
    if not t:
        return "", ""

    def _insert_space_before_key(s: str) -> str:
        return re.sub(
            r"(?i)(?<!\s)(size|color|colour)\s*:",
            lambda m: " " + m.group(0),
            s,
        )

    t = _insert_space_before_key(t)
    parts = re.split(r"\s*,\s*(?=(?:Size|Color|Colour)\s*:)", t)

    sizes: List[str] = []
    colors: List[str] = []

    for part in parts:
        p = part.strip()
        if not p:
            continue
        p = _insert_space_before_key(p)

        m_size = re.search(
            r"(?i)\bSize\s*:\s*(.*?)(?=(?:\s+(?:Color|Colour)\s*:|\s+\||$))",
            p,
        )
        if m_size:
            v = m_size.group(1).strip().strip(",;")
            if v and v not in sizes:
                sizes.append(v)

        m_color = re.search(
            r"(?i)\b(?:Color|Colour)\s*:\s*(.*?)(?=(?:\s+\||$))",
            p,
        )
        if m_color:
            v = m_color.group(1).strip().strip(",;")
            if v and v not in colors:
                colors.append(v)

    return ", ".join(sizes), ", ".join(colors)


def _extract_attributes_raw(item) -> str:
    try:
        return _safe_text(item.locator('[data-hook="format-strip"]'))
    except Exception:
        return ""


def _safe_text(el) -> str:
    try:
        t = el.inner_text()
        t = t.replace("\r\n", "\n").replace("\r", "\n")
        t = " ".join(t.split())
        return t.strip()
    except Exception:
        return ""


def _collect_reviews_from_page_fast(page) -> List[Review]:
    try:
        items = page.eval_on_selector_all(
            '[data-hook="review"]',
            """els => {
              const norm = (s) => {
                if (!s) return '';
                return String(s).replace(/\\r\\n/g, '\\n').replace(/\\r/g, '\\n').replace(/\\s+/g, ' ').trim();
              };
              const pickText = (el, sel) => {
                const n = el.querySelector(sel);
                return n ? norm(n.innerText) : '';
              };
              const pickAttr = (el, sel, attr) => {
                const n = el.querySelector(sel);
                return n ? (n.getAttribute(attr) || '') : '';
              };
              return els.map(el => {
                const id = el.getAttribute('id') || '';
                const star = pickText(el, '[data-hook="review-star-rating"]') || pickText(el, '[data-hook="cmps-review-star-rating"]');
                const title = pickText(el, '[data-hook="review-title"]');
                const body = pickText(el, '[data-hook="review-body"]');
                const date = pickText(el, '[data-hook="review-date"]');
                const fmt = pickText(el, '[data-hook="format-strip"]');
                const vp = !!el.querySelector('span[data-hook="avp-badge"]');
                return {id, star, title, body, date, fmt, vp};
              });
            }""",
        )
    except Exception:
        return []

    if not items:
        return []

    result: List[Review] = []
    for it in items:
        rid = (it.get("id") or "").strip()
        star_text = it.get("star") or ""
        rating = _parse_rating(star_text) or 0.0
        title = it.get("title") or ""
        body = it.get("body") or ""
        date_text = it.get("date") or ""
        attributes_raw = it.get("fmt") or ""

        size, color = _parse_variant(attributes_raw)
        country, date_part = _parse_reviewed_in(date_text)
        review_date = date_part if date_part else date_text

        raw_excerpt = " ".join([t for t in [title, body] if t]).strip()
        if len(raw_excerpt) > 400:
            raw_excerpt = raw_excerpt[:397] + "..."

        result.append(
            Review(
                marketplace="",
                asin="",
                review_id=rid,
                review_date=review_date,
                rating=rating,
                title=title,
                body=body,
                is_verified_purchase=bool(it.get("vp")),
                variant_size=size,
                variant_color=color,
                reviewer_country=country,
                raw_excerpt=raw_excerpt,
                attributes_raw=attributes_raw,
                attributes={},
            )
        )

    return result


def _collect_reviews_from_page(page) -> List[Review]:
    fast = _collect_reviews_from_page_fast(page)
    if fast:
        return fast

    items = page.locator('[data-hook="review"]')
    count = items.count()
    result: List[Review] = []
    for i in range(count):
        item = items.nth(i)
        rid = item.get_attribute("id") or ""

        star_text = _safe_text(item.locator('[data-hook="review-star-rating"]'))
        if not star_text:
            star_text = _safe_text(item.locator('[data-hook="cmps-review-star-rating"]'))
        rating = _parse_rating(star_text) or 0.0

        title = _safe_text(item.locator('[data-hook="review-title"]'))
        body = _safe_text(item.locator('[data-hook="review-body"]'))
        date_text = _safe_text(item.locator('[data-hook="review-date"]'))

        attributes_raw = _extract_attributes_raw(item)
        size, color = _parse_variant(attributes_raw)

        country, date_part = _parse_reviewed_in(date_text)
        review_date = date_part if date_part else date_text

        is_vp = item.locator('span[data-hook="avp-badge"]').count() > 0

        raw_excerpt = " ".join([t for t in [title, body] if t]).strip()
        if len(raw_excerpt) > 400:
            raw_excerpt = raw_excerpt[:397] + "..."

        result.append(
            Review(
                marketplace="",
                asin="",
                review_id=rid,
                review_date=review_date,
                rating=rating,
                title=title,
                body=body,
                is_verified_purchase=is_vp,
                variant_size=size,
                variant_color=color,
                reviewer_country=country,
                raw_excerpt=raw_excerpt,
                attributes_raw=attributes_raw,
                attributes={},
            )
        )
    return result


def _collect_reviews_from_text(page) -> List[Review]:
    try:
        text = page.inner_text("body")
    except Exception:
        return []

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    joined: List[str] = []
    for ln in lines:
        if "out of 5 stars" in ln and "Reviewed in" in ln:
            joined.append(ln)

    out: List[Review] = []
    for idx, ln in enumerate(joined[:50]):
        rating = _parse_rating(ln) or 0.0
        country, date_part = _parse_reviewed_in(ln)
        size, color = _parse_variant(ln)
        review_date = date_part
        out.append(
            Review(
                marketplace="",
                asin="",
                review_id=f"text-{idx}",
                review_date=review_date,
                rating=rating,
                title="",
                body="",
                is_verified_purchase=("Verified Purchase" in ln),
                variant_size=size,
                variant_color=color,
                reviewer_country=country,
                raw_excerpt=ln[:400],
                attributes_raw=ln[:400],
                attributes={},
            )
        )
    return out


def _ensure_reviews_page(page, marketplace: str, asin: str) -> None:
    if asin and "/product-reviews/" not in page.url:
        page.goto(_reviews_url(marketplace, asin), wait_until="domcontentloaded")


def _stabilize_reviews_dom(page) -> None:
    try:
        page.wait_for_load_state("domcontentloaded", timeout=8000)
    except Exception:
        pass
    try:
        page.wait_for_timeout(150)
    except Exception:
        pass
    try:
        page.wait_for_selector('[data-hook="review"]', timeout=10000)
    except Exception:
        pass
    _maybe_accept_cookies(page)
    try:
        loc = page.locator("#cm_cr-review_list").first
        if loc.count() > 0:
            loc.scroll_into_view_if_needed(timeout=2000)
            page.wait_for_timeout(150)
    except Exception:
        pass


def _goto_reviews_from_product_page(page, marketplace: str, asin: str) -> bool:
    if "/product-reviews/" in page.url:
        return True
    try:
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(300)
    except Exception:
        pass

    candidates = [
        'a:has-text("See more reviews")',
        'a[href*="cm_cr_dp_d_show_all_btm"]',
        'a[href*="product-reviews"][href*="show_all"]',
        'a[href*="product-reviews"][href*="show_all_btm"]',
        'a[href*="product-reviews"][href*="cm_cr_dp_d_show_all_btm"]',
        'a[href*="/product-reviews/"]',
    ]

    for sel in candidates:
        try:
            link = page.locator(sel).first
            if link.count() <= 0:
                continue
            href = link.get_attribute("href") or ""
            if not href:
                continue
            next_url = urljoin(page.url, href)
            page.goto(next_url, wait_until="domcontentloaded")
            return "/product-reviews/" in page.url
        except Exception:
            continue

    if asin:
        page.goto(_reviews_url(marketplace, asin), wait_until="domcontentloaded")
        return "/product-reviews/" in page.url

    return False


def _get_progress_marker(page) -> Tuple[str, str, str, int, str, str]:
    try:
        q = parse_qs(urlparse(page.url).query)
        page_number = (q.get("pageNumber") or [""])[0]
        token = (q.get("nextPageToken") or [""])[0]
        sort_by = (q.get("sortBy") or [""])[0]
    except Exception:
        page_number, token, sort_by = "", "", ""

    count = 0
    first_id = ""
    last_id = ""
    try:
        items = page.locator('[data-hook="review"]')
        count = items.count()
        if count > 0:
            first_id = items.first.get_attribute("id") or ""
            last_id = items.nth(count - 1).get_attribute("id") or ""
    except Exception:
        count = 0
        first_id = ""
        last_id = ""

    return page.url, page_number, token, count, first_id, last_id


def _is_progressed(before: Tuple[str, str, str, int, str, str], after: Tuple[str, str, str, int, str, str]) -> bool:
    before_url, before_page, before_token, before_count, before_first, before_last = before
    after_url, after_page, after_token, after_count, after_first, after_last = after

    if after_url != before_url:
        q_before = parse_qs(urlparse(before_url).query)
        q_after = parse_qs(urlparse(after_url).query)
        if (q_before.get("pageNumber") or [""])[0] != (q_after.get("pageNumber") or [""])[0]:
            return True
        if (q_before.get("nextPageToken") or [""])[0] != (q_after.get("nextPageToken") or [""])[0]:
            return True

    if before_page and after_page and before_page != after_page:
        return True
    if before_token and after_token and before_token != after_token:
        return True
    if before_count and after_count and after_count != before_count:
        return True
    if before_first and after_first and before_first != after_first:
        return True
    if before_last and after_last and before_last != after_last:
        return True

    return False


def _get_next_url(page) -> str:
    try:
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(300)
    except Exception:
        pass
    for sel in _PAGINATION_SELECTORS:
        try:
            link = page.locator(sel).first
            if link.count() <= 0:
                continue
            disabled = (link.get_attribute("aria-disabled") or "").lower()
            if disabled == "true":
                continue
            href = link.get_attribute("href") or ""
            if not href:
                continue
            href_l = href.lower()
            if "pagenumber=" not in href_l and "nextpagetoken=" not in href_l:
                continue
            return urljoin(page.url, href)
        except Exception:
            continue
    return ""


def _click_next(page) -> bool:
    try:
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(300)
    except Exception:
        pass

    for sel in _PAGINATION_SELECTORS:
        try:
            link = page.locator(sel).first
            if link.count() <= 0:
                continue
            try:
                link.scroll_into_view_if_needed(timeout=2000)
            except Exception:
                pass
            disabled = (link.get_attribute("aria-disabled") or "").lower()
            if disabled == "true":
                continue
            before_url = page.url
            try:
                before_first = page.locator('[data-hook="review"]').first.get_attribute("id") or ""
            except Exception:
                before_first = ""
            try:
                before_count = page.locator('[data-hook="review"]').count()
            except Exception:
                before_count = 0
            try:
                before_last = (
                    page.locator('[data-hook="review"]').nth(max(before_count - 1, 0)).get_attribute("id") or ""
                    if before_count > 0
                    else ""
                )
            except Exception:
                before_last = ""
            link.click(timeout=8000, force=True)
            try:
                page.wait_for_function(
                    """(beforeUrl, beforeFirst, beforeCount, beforeLast) => {
                      const items = document.querySelectorAll('[data-hook="review"]');
                      const count = items ? items.length : 0;
                      const first = count > 0 ? (items[0].getAttribute('id') || '') : '';
                      const last = count > 0 ? (items[count - 1].getAttribute('id') || '') : '';
                      const urlChanged = location.href !== beforeUrl;
                      const firstChanged = beforeFirst && first && first !== beforeFirst;
                      const lastChanged = beforeLast && last && last !== beforeLast;
                      const countIncreased = beforeCount && count && count > beforeCount;
                      return urlChanged || firstChanged || lastChanged || countIncreased;
                    }""",
                    arg=[before_url, before_first, before_count, before_last],
                    timeout=15000,
                )
            except Exception:
                pass
            after_marker = _get_progress_marker(page)
            return _is_progressed((before_url, "", "", before_count, before_first, before_last), after_marker)
        except Exception:
            continue

    return False


def _goto_next_page_by_number(page, marketplace: str, asin: str, page_number: int) -> bool:
    if not asin or page_number <= 1:
        return False
    before_url = page.url
    try:
        before_first = page.locator('[data-hook="review"]').first.get_attribute("id") or ""
    except Exception:
        before_first = ""

    page.goto(_reviews_url_with_page(marketplace, asin, page_number), wait_until="domcontentloaded")
    try:
        page.wait_for_function(
            """(beforeUrl, beforeId) => {
              const el = document.querySelector('[data-hook="review"]');
              const id = el ? (el.getAttribute('id') || '') : '';
              const urlChanged = location.href !== beforeUrl;
              const idChanged = beforeId && id && id !== beforeId;
              return urlChanged || idChanged;
            }""",
            arg=[before_url, before_first],
            timeout=15000,
        )
    except Exception:
        pass

    after_url = page.url
    try:
        after_first = page.locator('[data-hook="review"]').first.get_attribute("id") or ""
    except Exception:
        after_first = ""

    if after_url == before_url and (not before_first or after_first == before_first):
        return False
    return True


def fetch_recent_reviews(
    product_url: str,
    review_limit: int,
    headless: bool,
    debug_dir: Optional[str] = None,
) -> Tuple[List[Review], Dict[str, Any]]:
    product_url = product_url.strip().replace("`", "")
    marketplace = _marketplace_from_url(product_url)
    asin = _asin_from_url(product_url)

    if not marketplace:
        raise ValueError("Unsupported marketplace. Only amazon.ae and amazon.com are supported in V1.")

    required_takeover = False

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            locale="en-US" if marketplace == "com" else "en-AE",
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()

        target_url = product_url
        page.goto(target_url, wait_until="domcontentloaded")
        _maybe_accept_cookies(page)

        for _ in range(5):
            content = page.content()
            if _looks_like_signin(page.url, content) or _looks_like_captcha(page.url, content):
                required_takeover = True
                _prompt_takeover("Amazon requires login or captcha verification.")
                page.goto(target_url, wait_until="domcontentloaded")
                _maybe_accept_cookies(page)
                page.wait_for_timeout(500)
                continue
            break

        if not asin:
            u = page.url
            asin = _asin_from_url(u)
            if not asin:
                try:
                    canonical = page.locator('link[rel="canonical"]').get_attribute("href") or ""
                    asin = _asin_from_url(canonical)
                except Exception:
                    asin = ""

        _goto_reviews_from_product_page(page, marketplace, asin)
        collected: List[Review] = []
        seen_ids = set()

        _ensure_reviews_page(page, marketplace, asin)
        _maybe_accept_cookies(page)
        _ensure_first_page(page, marketplace, asin)
        _maybe_accept_cookies(page)
        _ensure_sort_by_recent(page)
        _ensure_filter_all_stars(page)
        _stabilize_reviews_dom(page)
        try:
            page.wait_for_selector('[data-hook="review"]', timeout=20000)
        except Exception:
            _ensure_reviews_page(page, marketplace, asin)
            _ensure_first_page(page, marketplace, asin)
            _maybe_accept_cookies(page)
            _ensure_sort_by_recent(page)
            _ensure_filter_all_stars(page)
            _stabilize_reviews_dom(page)

        max_pages = max(3, (review_limit // 10) + 5)
        page_idx = 0
        stall_pages = 0
        while len(collected) < review_limit:
            loop_t0 = time.monotonic()
            page_idx += 1
            if page_idx > max_pages:
                _write_debug_artifacts(page, debug_dir, "pagination_max_pages_reached")
                break

            _ensure_reviews_page(page, marketplace, asin)
            print(f"page={page_idx} collected={len(collected)} url={page.url}", flush=True)
            before_len = len(collected)
            t_collect0 = time.monotonic()
            page_reviews = _collect_reviews_from_page(page)
            if not page_reviews:
                page_reviews = _collect_reviews_from_text(page)

            for r in page_reviews:
                if r.review_id and r.review_id in seen_ids:
                    continue
                seen_ids.add(r.review_id or f"idx-{len(seen_ids)}")
                r.marketplace = marketplace
                r.asin = asin
                collected.append(r)
                if len(collected) >= review_limit:
                    break

            if len(collected) >= review_limit:
                break
            dt_collect = time.monotonic() - t_collect0

            if page.locator('[data-hook="review"]').count() == 0:
                break

            if page_idx > 1 and len(collected) == before_len:
                stall_pages += 1
            else:
                stall_pages = 0
            if stall_pages >= 2:
                _write_debug_artifacts(page, debug_dir, f"pagination_no_progress_page_{page_idx}")
                break

            print(f"page={page_idx} collect_dt={round(dt_collect,3)} collected={len(collected)}", flush=True)

            t_page_move0 = time.monotonic()
            before_marker = _get_progress_marker(page)
            next_url = _get_next_url(page)
            moved = False
            if not next_url:
                _write_debug_artifacts(page, debug_dir, f"pagination_no_next_link_page_{page_idx}")
            if next_url:
                page.goto(next_url, wait_until="domcontentloaded")
                try:
                    page.wait_for_selector('[data-hook="review"]', timeout=20000)
                except Exception:
                    pass
                after_marker = _get_progress_marker(page)
                moved = _is_progressed(before_marker, after_marker)
            if not moved:
                moved = _click_next(page)
                after_marker = _get_progress_marker(page)
                if moved and not _is_progressed(before_marker, after_marker):
                    moved = False
            if not moved:
                moved = _goto_next_page_by_number(page, marketplace, asin, page_idx + 1)
                after_marker = _get_progress_marker(page)
                if moved and not _is_progressed(before_marker, after_marker):
                    moved = False

            if not moved:
                _write_debug_artifacts(page, debug_dir, f"pagination_failed_page_{page_idx}")
                break

            try:
                page.wait_for_load_state("domcontentloaded", timeout=15000)
            except PlaywrightTimeoutError:
                pass
            t_stab0 = time.monotonic()
            _stabilize_reviews_dom(page)
            dt_stab = time.monotonic() - t_stab0
            dt_move = time.monotonic() - t_page_move0
            print(
                f"page={page_idx} moved=1 move_dt={round(dt_move,3)} stabilize_dt={round(dt_stab,3)} total_dt={round(time.monotonic()-loop_t0,3)} collected={len(collected)}",
                flush=True,
            )

            content = page.content()
            if _looks_like_signin(page.url, content) or _looks_like_captcha(page.url, content):
                required_takeover = True
                _prompt_takeover("Amazon requires login or captcha verification.")
                page.goto(target_url, wait_until="domcontentloaded")
                _maybe_accept_cookies(page)
                _goto_reviews_from_product_page(page, marketplace, asin)
                _ensure_reviews_page(page, marketplace, asin)
                _ensure_first_page(page, marketplace, asin)
                _maybe_accept_cookies(page)
                _ensure_sort_by_recent(page)
                _ensure_filter_all_stars(page)
                _stabilize_reviews_dom(page)

        run_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        debug_artifacts: List[str] = []
        if len(collected) == 0:
            debug_artifacts = _write_debug_artifacts(page, debug_dir, "page_when_no_reviews")

        meta = FetchMeta(
            product_url=product_url,
            marketplace=marketplace,
            asin=asin,
            review_limit_requested=review_limit,
            review_count_collected=len(collected),
            sort_by="recent",
            run_timestamp_utc=run_ts,
            required_takeover=required_takeover,
        ).to_dict()
        if debug_artifacts:
            meta["debug_artifacts"] = debug_artifacts

        context.close()
        browser.close()

    return collected, meta
