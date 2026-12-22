import copy
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build as b

CFG = {"site_title": "모음", "site_description": "설명", "google_verification": "", "excerpt_length": 40,
       "blogs": [{"id": "one", "topic": "음악", "name": ""}, {"id": "two_b", "name": "둘"}], "exclude": []}


def feed(bid, *nums, title="제목 <b> & 끝"):
    items = "".join(f"""<item><category><![CDATA[여행]]></category><title><![CDATA[{title}]]></title>
<link><![CDATA[https://blog.naver.com/{bid}/{n}?fromRss=true&trackingCode=rss]]></link>
<description><![CDATA[<img src="x.jpg"/>본문 &amp; 내용 {'가나다 ' * 40}<script>bad()</script>]]></description>
<pubDate>Mon, 21 Dec 2026 23:30:00 +0900</pubDate></item>""" for n in nums)
    return f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>블로그 {bid}</title>{items}</channel></rss>'.encode()


class T(unittest.TestCase):
    def run_update(self, stored, feeds):
        def fake(bid, _):
            if feeds[bid] is None:
                raise OSError("down")
            return feeds[bid]
        with mock.patch.object(b, "fetch", fake):
            return b.update(CFG, stored, None)

    def test_merge_keeps_old_and_survives_one_failure(self):
        s = {}
        self.assertEqual(self.run_update(s, {"one": feed("one", 1), "two_b": feed("two_b", 9)}), [])
        self.assertEqual(self.run_update(s, {"one": feed("one", 2), "two_b": None}), ["two_b"])
        self.assertEqual(set(s["posts"]), {"one-1", "one-2", "two_b-9"})
        before = copy.deepcopy(s)
        self.run_update(s, {"one": feed("one", 2), "two_b": feed("two_b", 9)})
        self.assertEqual(s, before)

    def test_excerpt(self):
        post = b.parse_feed(feed("one", 1), "one", 40)[1]["one-1"]
        self.assertTrue(post["excerpt"].startswith("본문 & 내용"))
        self.assertNotIn("bad", post["excerpt"])
        self.assertLessEqual(len(post["excerpt"]), 41)
        self.assertEqual(post["url"], "https://blog.naver.com/one/1")

    def test_site(self):
        s = {}
        self.run_update(s, {"one": feed("one", 1, 2), "two_b": feed("two_b", 9)})
        cfg = {**CFG, "exclude": ["one-2"], "google_verification": '<meta name="google-site-verification" content="TOK">'}
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "site"
            self.assertEqual(b.build(cfg, s, "https://u.github.io/r", out), 2)
            locs = [e.text for e in ET.parse(out / "sitemap.xml").iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
            self.assertEqual(len(locs), 5)
            for u in locs:
                self.assertTrue((out / u.removeprefix("https://u.github.io/r/") / "index.html").exists(), u)
            for f in (b.ROOT / "static").iterdir():
                self.assertEqual((out / f.name).read_bytes(), f.read_bytes())
            home = (out / "index.html").read_text("utf-8")
            self.assertIn('content="TOK"', home)
            self.assertIn("제목 &lt;b&gt; &amp; 끝", home)
            self.assertIn("음악 | 블로그 one", home)
            self.assertIn("음악 | 블로그 one", (out / "one" / "index.html").read_text("utf-8"))

    def test_not_rss(self):
        with self.assertRaises(ValueError):
            b.parse_feed(b"<html></html>", "one", 40)


if __name__ == "__main__":
    unittest.main()
