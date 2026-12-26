"""模組分層：core/ 只能用標準庫與 core 自己；hooks 之間不能循環匯入（函式內的匯入也算）。"""
import ast
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "plugins" / "chutora" / "hooks"


def modules():
    out = {p.stem: p for p in HOOKS.glob("*.py")}
    for p in (HOOKS / "core").glob("*.py"):
        out["core" if p.stem == "__init__" else "core." + p.stem] = p
    return out


def imported(path):
    """這個檔匯入的模組名稱，含函式內的匯入；`from core import shell` 同時算 core 與 core.shell。"""
    names = set()
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            names |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            names.add("." * n.level + (n.module or ""))
            names |= {f"{n.module}.{a.name}" for a in n.names}
    return names


class LayersTest(unittest.TestCase):
    def test_core_never_imports_hooks(self):
        hooks = {m for m in modules() if m.split(".")[0] != "core"}
        for name, path in modules().items():
            if name.split(".")[0] == "core":
                self.assertEqual(imported(path) & hooks, set(), f"{name} 不該匯入 hook 模組")

    def test_core_runs_without_hooks_or_site_packages(self):
        """只把 core/ 複製出去，-S 關掉第三方套件，仍要全部匯入得了（別的工具就是這樣用）。"""
        import shutil
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(HOOKS / "core", Path(d) / "core")
            names = sorted(m for m in modules() if m.startswith("core."))
            r = subprocess.run([sys.executable, "-S", "-c", "import " + ", ".join(names)], cwd=d,
                               capture_output=True, text=True, env={"PATH": os.environ.get("PATH", "")})
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_no_import_cycles(self):
        mods = modules()
        graph = {m: imported(p) & set(mods) - {m} for m, p in mods.items()}
        done = set()

        def walk(m, trail):
            self.assertNotIn(m, trail, "循環匯入：" + " → ".join(trail + [m]))
            if m not in done:
                for d in sorted(graph[m]):
                    walk(d, trail + [m])
                done.add(m)

        for m in sorted(mods):
            walk(m, [])


if __name__ == "__main__":
    unittest.main()
