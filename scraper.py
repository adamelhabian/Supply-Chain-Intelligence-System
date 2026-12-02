import glob
import json
import os
import re
import time
from datetime import datetime, timezone
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"D:\ms-playwright")

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


SOURCES = [
    ("AutoSpare", "https://autospare.com.eg", 25),
    ("AutoSpare_Shop", "https://autospare.com.eg/shop", 25),
    ("AutoSpare_Filters", "https://autospare.com.eg/product-category/filters", 20),
    ("AutoSpare_Brakes", "https://autospare.com.eg/product-category/brakes", 20),
    ("AutoSpare_Oils", "https://autospare.com.eg/product-category/oils", 20),
    ("AutoSpare_Suspension", "https://autospare.com.eg/product-category/suspension", 20),
    ("AutoSpare_Electrical", "https://autospare.com.eg/product-category/electrical", 20),
    ("Tawfiqia", "https://tawfiqia.com/ar/shop", 20),
    ("BlackCircles", "https://www.blackcircles.com.eg", 15),
    ("ElezabyAuto", "https://elezabyautomotive.com", 15),
    ("AmazonEG_Parts", "https://www.amazon.eg/s?k=car+parts", 15),
    ("AmazonEG_Oil", "https://www.amazon.eg/s?k=engine+oil", 15),
    ("AmazonEG_Tires", "https://www.amazon.eg/s?k=car+tires", 15),
    ("AmazonEG_Battery", "https://www.amazon.eg/s?k=car+battery", 15),
]


def clean_txt(t):
    return re.sub(r"\s+", " ", str(t or "")).strip()


def get_price(txt):
    if not txt:
        return None
    for m in re.findall(r"\b\d{1,3}(?:,\d{3})*(?:\.\d+)?\b|\b\d+(?:\.\d+)?\b", str(txt)):
        try:
            v = float(m.replace(",", ""))
            if 30.0 <= v <= 400000.0:
                return v
        except ValueError:
            pass
    return None


def detect_cat(name, url):
    s = f"{name} {url}".lower()
    if "filter" in s or "فلتر" in s:
        return "Filters"
    if "brake" in s or "تيل" in s or "فرامل" in s:
        return "Brakes"
    if "oil" in s or "زيت" in s:
        return "Oils"
    if "tire" in s or "tyre" in s or "إطار" in s or "كاوتش" in s:
        return "Tires"
    if "battery" in s or "بطاري" in s:
        return "Batteries"
    return "Auto Parts"


def parse_page(soup, page_url, site, now_iso, seen):
    items = []
    nodes = soup.find_all(
        ["a", "div", "li", "article"],
        class_=re.compile(r"product|item|card|part|tyre|tire|catalog", re.I),
    ) or soup.find_all("a", href=True)

    for el in nodes:
        lines = [clean_txt(x) for x in el.get_text("\n", strip=True).splitlines() if clean_txt(x)]
        if not lines:
            continue
        blob = " | ".join(lines)
        if len(blob) < 6 or len(blob) > 600:
            continue
        pr = get_price(blob)
        if pr is None:
            continue

        title = lines[0][:120]
        if len(title) < 3 or re.fullmatch(r"[\d,.\s\-+/]+", title):
            continue

        key = f"{title.lower()}_{pr}"
        if key in seen:
            continue
        seen.add(key)

        lnk = el if el.name == "a" and el.has_attr("href") else el.find("a", href=True)
        surl = urljoin(page_url, lnk["href"]) if lnk else page_url
        pnum = f"{site[:2].upper()}{abs(hash(key)) % 10000000:07d}"

        items.append({
            "part_number": pnum,
            "part_name": title,
            "category": detect_cat(title, surl),
            "market": "EG",
            "price": pr,
            "currency": "EGP",
            "in_stock": True,
            "source_url": surl,
            "scraped_at": now_iso,
        })
    return items


def load_history():
    hist = []
    seen = set()
    for fp in sorted(glob.glob("data/bronze/raw_parts_*.json")):
        try:
            data = json.load(open(fp, encoding="utf-8"))
            if isinstance(data, list):
                for rec in data:
                    nm = clean_txt(str(rec.get("part_name", "")))
                    pr = rec.get("price")
                    if nm and pr:
                        k = f"{nm.lower()}_{pr}"
                        if k not in seen:
                            seen.add(k)
                            rec["part_name"] = nm
                            hist.append(rec)
        except Exception:
            pass
    return hist


def fetch_live_data():
    all_rows = []
    seen = set()
    now_iso = datetime.now(timezone.utc).isoformat()

    with sync_playwright() as p:
        br = p.chromium.launch(headless=True)
        pg = br.new_context(user_agent=UA).new_page()

        for site_label, base_url, max_p in SOURCES:
            print(f"=== Source: {site_label} ===")
            for pno in range(1, max_p + 1):
                sep = "&" if "?" in base_url else "?"
                url = base_url if pno == 1 else f"{base_url}{sep}page={pno}"
                try:
                    resp = pg.goto(url, timeout=25000, wait_until="domcontentloaded")
                    if resp and resp.status >= 400:
                        print(f"[{site_label}] HTTP {resp.status}")
                        break
                    pg.wait_for_timeout(1200)
                    for _ in range(3):
                        pg.evaluate("window.scrollBy(0, document.body.scrollHeight / 3)")
                        pg.wait_for_timeout(300)

                    soup = BeautifulSoup(pg.content(), "html.parser")
                    items = parse_page(soup, url, site_label, now_iso, seen)
                    all_rows.extend(items)
                    print(f"[{site_label}] Page {pno}: +{len(items)} | Total: {len(all_rows)}")
                    if len(items) == 0 and pno > 2:
                        break
                    time.sleep(0.5)
                except Exception as e:
                    print(f"[{site_label}] Page {pno} error: {e}")
                    break
        br.close()

    for rec in load_history():
        k = f"{str(rec.get('part_name', '')).strip().lower()}_{rec.get('price')}"
        if k not in seen and rec.get("price"):
            seen.add(k)
            all_rows.append(rec)

    os.makedirs("data/bronze", exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_fp = f"data/bronze/raw_parts_{ts}.json"
    with open(out_fp, "w", encoding="utf-8") as f:
        json.dump(all_rows, f, ensure_ascii=False, indent=2)

    print(f"\n[DONE] Total real records: {len(all_rows)} -> {out_fp}")
    return out_fp


if __name__ == "__main__":
    fetch_live_data()