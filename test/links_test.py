"""手元のページの内部リンクとLINEボタンのテスト（ネットにはつながない）
実行: python3 test/links_test.py

- サイト内のリンク（相対パス）が、手元のファイルとして全部ある
- トップ・sub-finder・teiki・services・billing が、互いに行き来できる
- LINEボタンが要るページにあり、URLはコードにある友だち追加URLと同じ
"""
import glob
import os
import re
import unittest
from html.parser import HTMLParser

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
LINE_URL = "https://line.me/R/ti/p/@823qtyqg"


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def hrefs(rel):
    p = _Links()
    p.feed(read(rel))
    return p.hrefs


def resolve(rel, href):
    """ページ rel からの相対リンク href を、ROOT からのファイルの道に直す（外部・#だけは None）"""
    if re.match(r"^[a-z]+:", href) or href.startswith("#") or href.startswith("//"):
        return None
    href = href.split("#")[0].split("?")[0]
    path = os.path.normpath(os.path.join(os.path.dirname(rel), href))
    if href.endswith("/") or href in ("", "."):
        path = os.path.join(path, "index.html")
    return os.path.relpath(path, ROOT) if not os.path.isabs(path) else path


PAGES = ["index.html", "sub-finder/index.html", "teiki/index.html"] + \
    sorted(os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "services/*.html"))) + \
    sorted(os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "billing/*.html")))


def links_to(rel):
    return {resolve(rel, h) for h in hrefs(rel)} - {None}


class LinksTest(unittest.TestCase):
    def test_internal_links_exist(self):
        for rel in PAGES:
            for target in links_to(rel):
                with self.subTest(page=rel, link=target):
                    self.assertTrue(os.path.isfile(os.path.join(ROOT, target)), f"{rel} → {target} がない")

    def test_hubs_link_each_other(self):
        hubs = {"index.html", "sub-finder/index.html", "teiki/index.html", "services/index.html", "billing/index.html"}
        for rel in hubs:
            others = hubs - {rel}
            with self.subTest(page=rel):
                self.assertEqual(others - links_to(rel), set(), f"{rel} から行けない一覧ページがある")

    def test_service_pages_link_finder(self):
        for rel in PAGES:
            if rel.startswith("services/") and rel != "services/index.html":
                with self.subTest(page=rel):
                    self.assertIn("sub-finder/index.html", links_to(rel))

    def test_line_button(self):
        for rel in PAGES:
            with self.subTest(page=rel):
                self.assertIn(LINE_URL, hrefs(rel), f"{rel} にLINEボタンがない")
        for rel in PAGES + ["line/src/format.js", "README.md"]:
            text = read(rel)
            for u in re.findall(r"https://line\.me/R/ti/p/[^\s\"')]+", text):
                with self.subTest(page=rel, url=u):
                    self.assertEqual(u, LINE_URL, "友だち追加URLが違う")


if __name__ == "__main__":
    unittest.main()
