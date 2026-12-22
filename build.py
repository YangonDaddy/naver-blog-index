"""네이버 블로그 RSS를 읽어 요약 사이트(HTML, sitemap.xml)를 만든다. 표준 라이브러리만 사용."""
import argparse
import html
import json
import os
import re
import shutil
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))
esc = html.escape


class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("script", "style")
        self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def excerpt(raw, limit):
    p = TextOnly()
    p.feed(raw or "")
    p.close()
    text = re.sub(r"[\s\u200b\ufeff]+", " ", "".join(p.parts)).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if " " in cut[limit // 2:]:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" .…") + "…"


def parse_feed(xml, blog_id, limit):
    """(블로그 제목, {글 키: 글}) 을 돌려준다."""
    if b"<!ENTITY" in xml:
        raise ValueError("RSS에 허용하지 않는 ENTITY 선언이 있습니다")
    channel = ET.fromstring(xml.strip()).find("channel")
    if channel is None:
        raise ValueError("RSS 형식이 아닙니다")
    posts = {}
    for item in channel.findall("item"):
        get = lambda k: (item.findtext(k) or "").strip()
        m = None
        for url in (get("link"), get("guid")):
            m = re.search(r"/%s/(\d+)" % re.escape(blog_id), url) or re.search(r"[?&]logNo=(\d+)", url)
            if m:
                break
        if not m or not get("title"):
            print(f"::warning::{blog_id}: 글 번호나 제목이 없는 항목을 건너뜁니다")
            continue
        try:
            when = parsedate_to_datetime(get("pubDate"))
            when = (when if when.tzinfo else when.replace(tzinfo=KST)).astimezone(KST)
        except (TypeError, ValueError):
            when = None
        posts[f"{blog_id}-{m[1]}"] = {
            "blog": blog_id,
            "title": get("title"),
            "url": f"https://blog.naver.com/{blog_id}/{m[1]}",
            "date": when.isoformat() if when else "",
            "category": get("category"),
            "excerpt": excerpt(get("description"), limit),
        }
    return (channel.findtext("title") or "").strip(), posts


def fetch(blog_id, feeds_dir):
    if feeds_dir:
        return (Path(feeds_dir) / f"{blog_id}.xml").read_bytes()
    req = urllib.request.Request(
        f"https://rss.blog.naver.com/{blog_id}.xml", headers={"User-Agent": "blog-index-builder/1.0"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def update(cfg, stored, feeds_dir):
    """저장된 글에 새 글을 합친다. RSS에서 밀려난 예전 글은 그대로 남긴다."""
    failed = []
    for blog in cfg["blogs"]:
        bid = blog["id"]
        try:
            title, posts = parse_feed(fetch(bid, feeds_dir), bid, cfg["excerpt_length"])
        except Exception as e:
            print(f"::error::{bid}: RSS를 읽지 못했습니다 ({e})")
            failed.append(bid)
            continue
        if not posts:
            print(f"::warning::{bid}: RSS에 글이 없습니다. 네이버 블로그 관리에서 RSS 공개 설정을 확인하세요")
        now = datetime.now(KST).isoformat(timespec="seconds")
        saved = stored.setdefault("posts", {})
        new = [k for k in posts if k not in saved]
        for key, post in posts.items():
            post["date"] = post["date"] or saved.get(key, {}).get("date") or now
            saved[key] = post
        if title:
            stored.setdefault("names", {})[bid] = title
        print(f"{bid}: 글 {len(posts)}개 확인, 새 글 {len(new)}개")
    return failed


CSS = """:root{color-scheme:light dark}
body{max-width:42rem;margin:0 auto;padding:1.5rem 1rem 4rem;font:1rem/1.7 system-ui,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;word-break:keep-all;overflow-wrap:anywhere}
a{color:inherit;text-underline-offset:.2em}h1{line-height:1.35;font-size:1.7rem}h2{font-size:1.15rem;margin:0}
nav{display:flex;flex-wrap:wrap;gap:.3rem 1rem}ul{list-style:none;padding:0}li{padding:1rem 0;border-top:1px solid #8885}
.meta{font-size:.875rem;opacity:.75}p{margin:.4rem 0}.intro{white-space:pre-line}
.go{display:inline-block;margin-top:1rem;padding:.6rem 1rem;border:1px solid;border-radius:.4rem;text-decoration:none}"""


def page(cfg, base, path, title, desc, body, head=""):
    url = esc(base + path)
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
{head}<style>{CSS}</style>
</head>
<body>
<p><a href="{esc(base)}">{esc(cfg["site_title"])}</a></p>
{body}
</body>
</html>
"""


def build(cfg, stored, base, out):
    base = base.rstrip("/") + "/"
    out = Path(out)
    shutil.rmtree(out, ignore_errors=True)
    if (ROOT / "static").is_dir():
        shutil.copytree(ROOT / "static", out)  # 구글 소유권 확인 파일 등 그대로 올릴 파일
    names = {b["id"]: b.get("name") or stored.get("names", {}).get(b["id"]) or b["id"] for b in cfg["blogs"]}
    topics = {b["id"]: b.get("topic", "") for b in cfg["blogs"]}
    labels = {i: f"{topics[i]} | {n}" if topics[i] else n for i, n in names.items()}
    posts = []
    for key, p in stored.get("posts", {}).items():
        if p["blog"] not in names or key in cfg["exclude"]:
            continue
        intro = ROOT / "intros" / f"{key}.txt"
        text = intro.read_text("utf-8").strip() if intro.exists() else p["excerpt"]
        posts.append({**p, "key": key, "text": text, "path": f"posts/{key}/"})
    posts.sort(key=lambda p: (p["date"], p["key"]), reverse=True)

    def write(path, content):
        f = out / path / "index.html" if path == "" or path.endswith("/") else out / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, "utf-8")

    def listing(items):
        return "<ul>" + "".join(
            f'<li><h2><a href="{esc(base + p["path"])}">{esc(p["title"])}</a></h2>'
            f'<p class="meta">{esc(labels[p["blog"]])} · {p["date"][:10]}</p>'
            f'<p>{esc(excerpt(esc(p["text"]), cfg["excerpt_length"]))}</p></li>' for p in items) + "</ul>"

    nav = "<nav>" + "".join(f'<a href="{esc(base)}{b}/">{esc(n)}</a>' for b, n in labels.items()) + "</nav>"
    token = cfg["google_verification"].strip()
    m = re.search(r'content="([^"]+)"', token)  # 메타태그를 통째로 붙여 넣어도 된다
    token = m[1] if m else token
    head = f'<meta name="google-site-verification" content="{esc(token)}">\n' if token else ""
    write("", page(cfg, base, "", cfg["site_title"], cfg["site_description"],
                   f'<h1>{esc(cfg["site_title"])}</h1><p>{esc(cfg["site_description"])}</p>{nav}{listing(posts)}', head))
    urls = [("", posts[0]["date"] if posts else "")]
    for bid, name in labels.items():
        mine = [p for p in posts if p["blog"] == bid]
        write(f"{bid}/", page(cfg, base, f"{bid}/", f'{name} | {cfg["site_title"]}', f"{name} 블로그의 글 목록",
                              f'<h1>{esc(name)}</h1><p><a href="https://blog.naver.com/{esc(bid)}">네이버 블로그 바로가기</a></p>{listing(mine)}'))
        urls.append((f"{bid}/", mine[0]["date"] if mine else ""))
    for p in posts:
        meta = " · ".join(x for x in (labels[p["blog"]], p["category"], p["date"][:10]) if x)
        desc = excerpt(esc(p["text"]), 160) or p["title"]
        write(p["path"], page(cfg, base, p["path"], p["title"], desc,
                              f'<article><h1>{esc(p["title"])}</h1><p class="meta">{esc(meta)}</p>'
                              f'<p class="intro">{esc(p["text"])}</p>'
                              f'<a class="go" href="{esc(p["url"])}">네이버 블로그에서 전체 글 읽기</a></article>'))
        urls.append((p["path"], p["date"]))
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"<url><loc>{esc(base + u)}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>\n" for u, d in urls)
          + "</urlset>\n")
    return len(posts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default=os.environ.get("SITE_URL") or "http://localhost:8000/")
    ap.add_argument("--out", default="_site")
    ap.add_argument("--data", default=str(ROOT / "data" / "posts.json"))
    ap.add_argument("--feeds-dir", help="테스트용: 네트워크 대신 이 폴더의 <블로그아이디>.xml 사용")
    a = ap.parse_args()
    cfg = json.loads((ROOT / "config.json").read_text("utf-8"))
    data = Path(a.data)
    stored = json.loads(data.read_text("utf-8")) if data.exists() else {}
    failed = update(cfg, stored, a.feeds_dir)
    if len(failed) == len(cfg["blogs"]):
        sys.exit("모든 블로그의 RSS를 읽지 못해 사이트를 바꾸지 않고 멈춥니다")
    data.write_text(json.dumps(stored, ensure_ascii=False, indent=1, sort_keys=True) + "\n", "utf-8")
    print(f"페이지 생성 완료: 글 {build(cfg, stored, a.base_url, a.out)}개")


if __name__ == "__main__":
    main()
