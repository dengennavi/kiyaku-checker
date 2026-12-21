#!/usr/bin/env python3
"""URLの点検（重複URL・canonical・サイトマップ）— 規約チェッカー

毎朝の報告（クラウドの定期実行）から動かす。外部ライブラリ不要（標準ライブラリだけ）。
外へのアクセスはこのサイト（dengennavi.github.io/kiyaku-checker）だけ。

出力（標準出力）:
  1行目  「OK URLの点検（重複URL・canonical・サイトマップ）」または「NG …」
  2行目〜 NG のときだけ、1件1行で「  - <URL>: <どうなっているか>」
終了コード: OK=0 / NG=1（点検そのものが途中で失敗しても NG と理由を出して 1 で終わる）

使い方:  python3 scripts/url_check.py
テスト:  python3 test/url_check_test.py
"""
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from xml.etree import ElementTree

# ===== 点検の対象・期待値（ここだけ見れば分かるように1か所にまとめる） =====
BASE = "https://dengennavi.github.io/kiyaku-checker/"   # 本番URL（トップ）
SITEMAP = BASE + "sitemap.xml"

# 重複URL → 正しい本番URL。
# 合格: 301/308 で正しいURLへ移る／404・410／開けない（証明書が合わない・名前が引けない）。
# canonical_ok=True のものは GitHub Pages の仕組み上 200 を止められないので、
#   200 でも canonical が正しいURLを指していれば合格。
DUPLICATES = [
    # http → https（GitHub Pages が 301 で移す）
    {"url": "http://dengennavi.github.io/kiyaku-checker/", "target": BASE},
    {"url": "http://dengennavi.github.io/kiyaku-checker/legal.html", "target": BASE + "legal.html"},
    # www付き（github.io に www は無い。開けない・404 なら合格）
    {"url": "https://www.dengennavi.github.io/kiyaku-checker/", "target": BASE},
    {"url": "http://www.dengennavi.github.io/kiyaku-checker/", "target": BASE},
    # 末尾の / なし → / ありへ 301
    {"url": "https://dengennavi.github.io/kiyaku-checker", "target": BASE},
    # /index.html（GitHub Pages は 200 を返す → canonical で済ませる）
    {"url": BASE + "index.html", "target": BASE, "canonical_ok": True},
    {"url": BASE + "teiki/index.html", "target": BASE + "teiki/", "canonical_ok": True},
    {"url": BASE + "services/index.html", "target": BASE + "services/", "canonical_ok": True},
    # .html なし（GitHub Pages は 200 を返す → canonical で済ませる）
    {"url": BASE + "legal", "target": BASE + "legal.html", "canonical_ok": True},
    {"url": BASE + "services/netflix", "target": BASE + "services/netflix.html", "canonical_ok": True},
]
# PHPのサイトではないので「○○.php/何か」は対象外。古い仮アドレス・別ドメインは記録に無い。

NOT_FOUND_URL = BASE + "__url_check_404__"   # 404（または410）になるはず
TIMEOUT = 8          # 1件ごとの秒数
MAX_REQUESTS = 60    # 1回の点検で出すリクエストの上限
TOTAL_BUDGET = 150   # 点検全体の秒数の上限
UA = "kiyaku-checker-url-check/1.0"
TITLE = "URLの点検（重複URL・canonical・サイトマップ）"
# ==========================================================================


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


class Result:
    def __init__(self, code=None, location="", body="", error=""):
        self.code, self.location, self.body, self.error = code, location, body, error


class Fetcher:
    """リダイレクトを追わずに1回だけ取る。回数と時間の上限を守る。"""

    def __init__(self):
        self.count, self.start = 0, time.monotonic()

    def __call__(self, url):
        if self.count >= MAX_REQUESTS:
            raise RuntimeError(f"リクエストが上限（{MAX_REQUESTS}件）を超えた")
        if time.monotonic() - self.start > TOTAL_BUDGET:
            raise RuntimeError(f"点検が{TOTAL_BUDGET}秒を超えた")
        self.count += 1
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with _opener.open(req, timeout=TIMEOUT) as r:
                return Result(r.status, r.headers.get("Location", ""),
                              r.read(2_000_000).decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            return Result(e.code, e.headers.get("Location", "") if e.headers else "")
        except Exception as e:  # 接続できない・証明書・タイムアウト
            reason = getattr(e, "reason", e)
            return Result(None, error=f"{type(reason).__name__}: {reason}")


class _HeadParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals, self.noindex = [], False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonicals.append(a.get("href", ""))
        if tag == "meta" and a.get("name", "").lower() == "robots" and "noindex" in a.get("content", "").lower():
            self.noindex = True


def parse_head(html):
    p = _HeadParser()
    try:
        p.feed(html)
    except Exception:
        pass
    return p.canonicals, p.noindex


def _desc(r):
    if r.code is None:
        return f"開けない（{r.error}）"
    s = f"HTTP {r.code}"
    if r.location:
        s += f" → {r.location}"
    return s


def check_page(url, r):
    """サイトマップに載っているページ。問題があれば説明、無ければ None。"""
    if r.code != 200:
        return f"{_desc(r)}（200のはず）"
    canon, noindex = parse_head(r.body)
    if noindex:
        return None  # わざと noindex にしているページは対象外
    if len(canon) != 1:
        return f"HTTP 200、canonical が {len(canon)} 個（1つのはず）" + (f"：{', '.join(canon)}" if canon else "")
    if canon[0] != url:
        return f"HTTP 200、canonical → {canon[0]}（自分自身のはず）"
    return None


def check_duplicate(d, r):
    """重複URL。問題があれば説明、無ければ None。"""
    target = d["target"]
    if r.code is None:
        return None  # 開けない＝重複にならない
    if r.code in (404, 410):
        return None
    if r.code in (301, 308):
        return None if r.location == target else f"{_desc(r)}（{target} へ移るはず）"
    if r.code == 200 and d.get("canonical_ok"):
        canon, _ = parse_head(r.body)
        if canon == [target]:
            return None
        return f"HTTP 200、canonical → {', '.join(canon) or 'なし'}（{target} のはず）"
    return f"{_desc(r)}（301で {target} へ移るか404のはず）"


def check_not_found(r):
    if r.code in (404, 410):
        return None
    return f"{_desc(r)}（存在しないURLは404のはず）"


def run(fetch):
    """問題の一覧 [(URL, 説明)] を返す。"""
    problems = []
    r = fetch(SITEMAP)
    urls = []
    if r.code != 200:
        problems.append((SITEMAP, f"{_desc(r)}（サイトマップが開けない）"))
    else:
        try:
            root = ElementTree.fromstring(r.body.encode("utf-8"))
            urls = [e.text.strip() for e in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc") if e.text]
            if not urls:
                problems.append((SITEMAP, "HTTP 200、URLが1件も無い"))
        except ElementTree.ParseError as e:
            problems.append((SITEMAP, f"HTTP 200、XMLとして読めない（{e}）"))
    for u in urls:
        if not u.startswith(BASE):
            problems.append((u, f"サイトマップに本番URL（{BASE}）以外が載っている"))
            continue
        p = check_page(u, fetch(u))
        if p:
            problems.append((u, p))
    for d in DUPLICATES:
        p = check_duplicate(d, fetch(d["url"]))
        if p:
            problems.append((d["url"], p))
    p = check_not_found(fetch(NOT_FOUND_URL))
    if p:
        problems.append((NOT_FOUND_URL, p))
    return problems, len(urls)


def main():
    fetch = Fetcher()
    try:
        problems, n = run(fetch)
    except Exception as e:
        print(f"NG {TITLE}")
        print(f"  - 点検が途中で止まった：{type(e).__name__}: {e}")
        return 1
    if problems:
        print(f"NG {TITLE}")
        for u, p in problems:
            print(f"  - {u}: {p}")
        return 1
    print(f"OK {TITLE}")
    print(f"  （サイトマップ {n}件・重複URL {len(DUPLICATES)}件・404 1件、計{fetch.count}リクエスト）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
