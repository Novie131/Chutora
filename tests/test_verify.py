"""tools/verify.py 測試：漏改要抓到、改完要放行、剛好同值只報數量、沒辦法檢查時要明說。"""
import contextlib
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("verify", ROOT / "tools" / "verify.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

PY = {
    "shop/cart.py": "MAX_QTY = 10\n\n\ndef add(cart, qty):\n    if qty > MAX_QTY:\n        raise ValueError(qty)\n",
    "shop/form.py": "def qty_options():\n    return list(range(1, 11))\n",
    "shop/report.py": "def top_pages(rows):\n    return rows[:10]\n",
}
JS = {
    "src/api.ts": "export const REQUEST_TIMEOUT = 5;\n",
    "src/client.js": "// timeout 5 秒\nexport function request(url) {\n  return go(url, { timeout: 5_000 });\n}\n",
    "src/grid.tsx": "export const Grid = () => draw(5);\n",
}


class VerifyTest(unittest.TestCase):
    def repo(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.git(d, "init", "-q")
        self.write(d, files)
        self.commit(d)
        return d

    def git(self, d, *args):
        subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

    def commit(self, d):
        self.git(d, "add", "-A")
        self.git(d, "commit", "-qm", "x")

    def write(self, d, files):
        for name, text in files.items():
            (d / name).parent.mkdir(parents=True, exist_ok=True)
            (d / name).write_text(text, encoding="utf-8")

    def edit(self, d, name, old, new):
        text = (d / name).read_text(encoding="utf-8")
        self.assertIn(old, text)
        (d / name).write_text(text.replace(old, new), encoding="utf-8")

    def run_cli(self, d, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = v.main(["--repo", str(d), *args])
        return code, out.getvalue(), err.getvalue()

    def test_missed_place_is_reported(self):
        d = self.repo(PY)
        self.edit(d, "shop/cart.py", "10", "20")
        code, out, _ = self.run_cli(d, "--old", "10")
        self.assertEqual(code, 1)
        self.assertIn("shop/form.py:2", out)
        self.assertNotIn("shop/report.py", out)      # 剛好同值、無關：只報數量
        self.assertIn("另有 1 行剛好同值", out)
        self.assertIn("shop/report.py:2", self.run_cli(d, "--old", "10", "--all")[1])

    def test_complete_change_passes(self):
        d = self.repo(PY)
        self.edit(d, "shop/cart.py", "10", "20")
        self.edit(d, "shop/form.py", "11", "21")
        self.assertEqual(self.run_cli(d, "--old", "10")[0], 0)

    def test_js_ts_milliseconds_and_comments(self):
        d = self.repo(JS)
        self.edit(d, "src/api.ts", "5", "8")
        likely, same = v.verify(str(d), ["5"])
        self.assertEqual([(h[1], h[2]) for h in likely], [("src/client.js", 3)])   # 註解那行不算
        self.assertEqual([h[1] for h in same], ["src/grid.tsx"])

    def test_chinese_goal_finds_related_line(self):
        d = self.repo({"a.py": "LIMIT = 10\n", "b.py": 'MSG = "每張訂單最多 10 件"\n', "c.py": "x = 10\n", "d.py": "y = 1\n"})
        self.edit(d, "a.py", "10", "20")
        self.assertEqual(v.verify(str(d), ["10"])[0], [])
        likely, _ = v.verify(str(d), ["10"], goal="訂單數量上限改成 20 件")
        self.assertEqual([h[1] for h in likely], ["b.py"])

    def places(self, d, old, goal=""):
        likely, same = v.verify(str(d), [old], goal=goal)
        return {(h[1], h[2]) for h in likely}, {(h[1], h[2]) for h in same}

    def test_small_project_where_every_file_shares_the_name(self):
        """檔案少的時候，相關的詞本來就每個檔都有，不能因此當成無關。"""
        for total in range(2, 6):
            d = self.repo({f"m{i}.py": "FREE_AT = 50\n" for i in range(total)})
            self.edit(d, "m0.py", "50", "60")
            self.assertEqual(self.places(d, "50"), ({(f"m{i}.py", 1) for i in range(1, total)}, set()), total)

    def test_small_project_with_name_only_nearby(self):
        d = self.repo({
            "config.py": "FREE_SHIPPING_AT = 50\n",
            "cart.py": "def shipping(order):\n    return 0 if order.total >= 50 else 5\n",
            "banner.py": "def banner(order):\n    left = 50 - order.total\n    return f'{left} more for free shipping'\n",
            "font.py": "SIZE = 50\n"})
        self.edit(d, "config.py", "50", "60")
        self.assertEqual(self.places(d, "50"), ({("cart.py", 2), ("banner.py", 2)}, {("font.py", 1)}))

    def test_common_word_counts_when_it_goes_with_the_old_value(self):
        """超過一半的檔都有這個詞，但幾乎只出現在有舊值的檔：算相關。"""
        d = self.repo({**{f"m{i}.py": "FREE_AT = 50\n" for i in range(6)}, "use.py": "from m0 import FREE_AT\n",
                       **{f"n{i}.py": "x = 1\n" for i in range(4)}})
        self.edit(d, "m0.py", "50", "60")
        self.assertEqual(self.places(d, "50"), ({(f"m{i}.py", 1) for i in range(1, 6)}, set()))

    def test_word_used_all_over_the_project_is_not_a_clue(self):
        d = self.repo({"limit.py": "ORDER_LIMIT = 50\n", "recent.py": "def recent(order):\n    return order.rows[:50]\n",
                       **{f"n{i}.py": "def run(order):\n    return order\n" for i in range(8)}})
        self.edit(d, "limit.py", "50", "60")
        self.assertEqual(self.places(d, "50"), (set(), {("recent.py", 2)}))

    def test_value_forms(self):
        def hit(old, line):
            return any(v.re.search(p, line) for p in v.patterns(old))
        for old, yes, no in [
            ("10", ["x = 10", "10.0", "1_000", "10000", "range(1, 11)", "n < 11"], ["n // 1000", "s * 1000", "1000 * s", "10px", "v10", "110", "1.10", "x = 11"]),
            ("5%", ["0.05", "* 1.05", "* 0.95", "/ 20", "bps = 500", "5%", "5 / 100"], ["0.055", "x = 5", "20"]),
            ("49.99", ["49.99", "cents = 4999"], ["149.99", "49.995"]),
            ("on_hold", ["on_hold", "on-hold", "onHold", "ON_HOLD"], ["on_holder", "hold"]),
            ("/foo\\d/", ["foo1"], ["foo"]),
            # 緊貼中文；全形與不換行空白照樣算空白；自訂正規式的 \w 仍然比得到中文
            ("10", ["最多10件", "n <\u300011"], ["共110件", "v10版", "1.10版"]),
            ("5%", ["打5%折", "加收5/100", "費率0.05倍", "5\u3000%", "5\u00a0%"], ["打15%折"]),
            ("5%", ["打5％折", "5\u3000％"], ["打15％折"]),
            ("5％", ["打5％折", "打5%折", "0.05"], ["x = 5", "打15％折"]),   # --old 本身給全形也算百分比
            ("49.99", ["售價49.99元"], ["售價149.99元"]),
            ("/最多\\w+件/", ["最多十件"], ["最多件"]),
        ]:
            for line in yes:
                self.assertTrue(hit(old, line), (old, line))
            for line in no:
                self.assertFalse(hit(old, line), (old, line))

    def test_value_glued_to_chinese_is_reported(self):
        msg = {"msg.py": 'A = "最多10件"\nB = "打5%折"\nC = "滿50元免運"\n',
               "msg.json": '{"a": "最多10件",\n "b": "打5%折",\n "c": "滿50元免運"}\n'}
        d = self.repo({"limit.py": 'MAX_QTY = 10\nRATE = "5%"\nFREE = 50\n', **msg})
        self.write(d, {"limit.py": 'MAX_QTY = 20\nRATE = "8%"\nFREE = 80\n'})
        for old, line in (("10", 1), ("5%", 2), ("50", 3)):
            likely, same = v.verify(str(d), [old])
            self.assertEqual({(h[1], h[2]) for h in likely + same}, {("msg.py", line), ("msg.json", line)}, old)

    def test_change_on_line_glued_to_chinese_counts_as_touched(self):
        d = self.repo({"a.py": 'A = "最多10件"\n'})
        self.edit(d, "a.py", "10", "20")
        self.assertNotIn("沒有動到", self.run_cli(d, "--old", "10")[1])

    def test_prose_dates_and_format_width_are_ignored(self):
        d = self.repo({"cart.py": "MAX_QTY = 10\n",
                       "qty.py": '"""qty 說明\n最多 10 個\n"""\nqty = f"{0:>10}"\nday = "2026-10-10"\nc = "\\033[10m"  # 10\n',
                       "qty.js": "/* qty\n   10\n*/\nconst qty = 1;\n"})
        self.edit(d, "cart.py", "10", "20")
        self.assertEqual(v.verify(str(d), ["10"]), ([], []))

    def test_assigned_multiline_string_is_still_checked(self):
        d = self.repo({"cart.py": "MAX_QTY = 10\n", "sql.py": 'Q = """\nselect qty\nwhere qty <= 10\n"""\n'})
        self.edit(d, "cart.py", "10", "20")
        self.assertEqual([(h[1], h[2]) for h in v.verify(str(d), ["10"])[0]], [("sql.py", 3)])

    def test_base_covers_committed_change(self):
        d = self.repo(PY)
        self.edit(d, "shop/cart.py", "10", "20")
        self.commit(d)
        self.assertEqual(self.run_cli(d, "--old", "10")[0], 2)
        self.assertEqual(self.run_cli(d, "--old", "10", "--base", "HEAD~1")[0], 1)

    def test_tests_and_docs_are_skipped(self):
        d = self.repo({**PY, "tests/test_qty.py": "qty = 10\n", "docs/qty.py": "qty = 10\n"})
        self.edit(d, "shop/cart.py", "10", "20")
        self.edit(d, "shop/form.py", "11", "21")
        self.assertEqual(self.run_cli(d, "--old", "10")[0], 0)

    def test_output_is_capped(self):
        d = self.repo({"cart.py": "MAX_QTY = 10\n", "qty.py": "qty = 10\n" * 50})
        self.edit(d, "cart.py", "10", "20")
        _, out, _ = self.run_cli(d, "--old", "10")
        self.assertEqual(out.count("qty.py:"), v.MAX_SHOW)
        self.assertIn("另外 30 行", out)

    def test_warns_when_change_never_touched_old_value(self):
        d = self.repo(PY)
        self.edit(d, "shop/cart.py", "ValueError", "TypeError")
        self.assertIn("沒有動到 10", self.run_cli(d, "--old", "10")[1])
        self.edit(d, "shop/cart.py", "10", "20")
        self.assertNotIn("沒有動到", self.run_cli(d, "--old", "10")[1])

    def test_cannot_check_is_not_a_pass(self):
        d = self.repo(PY)
        self.assertEqual(self.run_cli(d, "--old", "10")[0], 2)          # 沒有改動
        self.edit(d, "shop/cart.py", "10", "20")
        self.assertEqual(self.run_cli(d, "--old", "/(/")[0], 2)         # 正規式寫錯
        self.assertEqual(self.run_cli(d, "--old", "10", "--base", "no-such")[0], 2)
        with tempfile.TemporaryDirectory() as plain:
            self.assertEqual(self.run_cli(plain, "--old", "10")[0], 2)  # 不是 Git 專案


if __name__ == "__main__":
    unittest.main()
