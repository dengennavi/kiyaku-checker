"""scripts/url_check.py の判定のテスト（ネットにはつながない）
実行: python3 test/url_check_test.py
"""
import importlib.util
import os
import unittest

_p = os.path.join(os.path.dirname(__file__), "..", "scripts", "url_check.py")
_s = importlib.util.spec_from_file_location("url_check", _p)
uc = importlib.util.module_from_spec(_s)
_s.loader.exec_module(uc)
R = uc.Result
B = uc.BASE


def page(canon, noindex=False):
    links = "".join(f'<link rel="canonical" href="{c}">' for c in canon)
    meta = '<meta name="robots" content="noindex">' if noindex else ""
    return f"<html><head>{meta}{links}</head></html>"


SITEMAP_XML = ('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
               f"<url><loc>{B}</loc></url><url><loc>{B}legal.html</loc></url></urlset>")


def good_site(url):
    if url == uc.SITEMAP:
        return R(200, body=SITEMAP_XML)
    if url in (B, B + "legal.html"):
        return R(200, body=page([url]))
    for d in uc.DUPLICATES:
        if d["url"] == url:
            if d.get("canonical_ok"):
                return R(200, body=page([d["target"]]))
            if url.startswith("https://www."):
                return R(None, error="SSLCertVerificationError")
            return R(301, location=d["target"])
    return R(404)


class T(unittest.TestCase):
    def test_good(self):
        problems, n = uc.run(good_site)
        self.assertEqual(problems, [])
        self.assertEqual(n, 2)

    def test_page(self):
        self.assertIsNone(uc.check_page(B, R(200, body=page([B]))))
        self.assertIn("2 個", uc.check_page(B, R(200, body=page([B, B]))))
        self.assertIn("0 個", uc.check_page(B, R(200, body=page([]))))
        self.assertIn("自分自身", uc.check_page(B, R(200, body=page([B + "x"]))))
        self.assertIn("HTTP 404", uc.check_page(B, R(404)))
        self.assertIsNone(uc.check_page(B, R(200, body=page([], noindex=True))))

    def test_duplicate(self):
        d = {"url": "http://x/", "target": B}
        self.assertIsNone(uc.check_duplicate(d, R(301, location=B)))
        self.assertIsNone(uc.check_duplicate(d, R(404)))
        self.assertIsNone(uc.check_duplicate(d, R(None, error="x")))
        self.assertIn("移るはず", uc.check_duplicate(d, R(301, location=B + "y")))
        self.assertIn("HTTP 200", uc.check_duplicate(d, R(200, body=page([B]))))
        c = dict(d, canonical_ok=True)
        self.assertIsNone(uc.check_duplicate(c, R(200, body=page([B]))))
        self.assertIn("canonical", uc.check_duplicate(c, R(200, body=page([B + "z"]))))

    def test_not_found(self):
        self.assertIsNone(uc.check_not_found(R(404)))
        self.assertIsNone(uc.check_not_found(R(410)))
        self.assertIn("HTTP 200", uc.check_not_found(R(200, body="top")))

    def test_bad_sitemap(self):
        def f(url):
            return R(200, body="<html>not xml") if url == uc.SITEMAP else good_site(url)
        problems, _ = uc.run(f)
        self.assertTrue(any("XML" in p for _, p in problems))


if __name__ == "__main__":
    unittest.main()
