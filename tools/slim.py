#!/usr/bin/env python3
"""包住一個指令，把安裝、建置、測試這類又長又重複的輸出瘦身後才印出來。不呼叫模型、不連網、不改設定。

用法：python3 slim.py [--mode economy|balanced|quality] [--] 指令 [參數…]
  python3 slim.py npm test                  結束碼跟原指令一樣
  python3 slim.py 'cd web && npm install'   只給一個字串時交給 bash（沒有就用 sh）執行
  npm test 2>&1 | python3 slim.py           也能接管線，但會看不到原指令的結束碼，瘦身也比較保守
指令失敗（結束碼不是 0）、讀檔類指令、JSON、不夠長的輸出都原樣印出。錯誤、警告、摘要、開頭與結尾一定保留。
有瘦身時完整原文留在系統暫存目錄，路徑寫在最後一行，保留最近 50 份。
stderr 會併進 stdout，而且等指令跑完才印，所以不要拿來包開發伺服器這類不會結束的指令。
注意：把這支加進 AI 工具的「自動允許」清單，等於允許它執行任何指令。
結束碼：同原指令；被訊號結束是 128+訊號、不能執行 126、找不到指令 127、用法錯誤 2。"""
import glob, os, re, shlex, shutil, signal, subprocess, sys, tempfile

HOOKS = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "plugins", "chutora", "hooks")
sys.path.insert(0, HOOKS)
from core.lang import lang  # noqa: E402
from core.slim import THRESHOLDS, classify, describe, shrink, structured  # noqa: E402

PREFIX = "chutora-raw-"
KEEP_RAW = 50
# stderr 併進來之後，JSON 前面可能先有幾行警告，所以不能只看第一個字
JSON_START = re.compile(r'^\s*(?:[\[{]\s*$|[\[{]\s*["\[{])', re.M)


def parse(argv):
    """回傳 (模式, 指令)；用法錯誤回傳 None。選項只認指令前面的，後面的都屬於原指令。"""
    mode, a = "balanced", list(argv)
    while a and a[0].startswith("-"):
        opt = a.pop(0)
        if opt == "--":
            break
        if opt.startswith("--mode="):
            mode = opt[len("--mode="):]
        elif opt == "--mode" and a:
            mode = a.pop(0)
        else:
            return None
    return (mode, a) if mode in THRESHOLDS else None


def execute(argv):
    """不需要瘦身：直接換成原指令，輸出、結束碼、訊號都跟沒包一樣。"""
    try:
        os.execvp(argv[0], argv)
    except OSError as e:
        return cannot_run(argv, e)


def cannot_run(argv, e):
    print(f"slim.py: {argv[0]}: {e.strerror}", file=sys.stderr)
    return 127 if isinstance(e, FileNotFoundError) else 126


def capture(argv, f):
    """跑指令，輸出直接寫進原文檔（不經過管線，中途被停也留得住），回傳結束碼。"""
    p = subprocess.Popen(argv, stdout=f, stderr=subprocess.STDOUT)
    signal.signal(signal.SIGINT, lambda *_: None)  # Ctrl-C 會直接送到原指令，這裡只要等它收尾
    signal.signal(signal.SIGTERM, lambda *_: p.send_signal(signal.SIGTERM))
    rc = p.wait()
    return rc if rc >= 0 else 128 - rc


def slimmed(data, kind, mode, path):
    """回傳瘦身後的文字；不該動或不值得動就回傳 None。"""
    if kind == "skip" or b"\0" in data:
        return None
    text = data.decode("utf-8", "replace")
    if structured(text) or JSON_START.search(text[:4000]):
        return None
    r = shrink(text, kind, mode)
    if not r:
        return None
    if lang() == "en":
        tag = f"[slim: {describe(r[1])} Full original: {path} (use grep or sed on it if you need anything omitted).]"
    else:
        tag = f"[slim：{describe(r[1])}完整原文：{path}（需要被略過的內容時用 grep 或 sed 查）。]"
    return r[0] + "\n" + tag + "\n"


def finish(path, kind, mode):
    """印出原文檔的內容。回傳 True＝有瘦身，原文檔要留著。
    另外開檔來讀：原指令留下的背景程式可能還在寫，共用同一個檔案位置會蓋掉開頭。"""
    new = None
    with open(path, "rb") as f:
        if kind:
            try:
                new = slimmed(f.read(), kind, mode, path)
            except Exception:  # 瘦身壞掉也不能讓輸出不見
                new = None
        try:
            if new is None:
                f.seek(0)
                shutil.copyfileobj(f, sys.stdout.buffer)
            else:
                sys.stdout.buffer.write(new.encode("utf-8", "replace"))
            sys.stdout.flush()
        except BrokenPipeError:  # 後面接的 head 之類先關了
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return new is not None


def remove(paths):
    for p in paths:
        try:
            os.remove(p)
        except OSError:
            pass


def rotate():
    def mtime(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return 0
    logs = glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), PREFIX + "*.log"))
    remove(sorted(logs, key=mtime)[:-KEEP_RAW])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    got = parse(argv)
    if not got or (not got[1] and sys.stdin.isatty()):
        print(__doc__, file=sys.stderr)
        return 2
    mode, cmd = got
    if len(cmd) == 1:
        kind, cmd = classify(cmd[0]), [shutil.which("bash") or "sh", "-c", cmd[0]]
    else:
        kind = classify(" ".join(map(shlex.quote, cmd))) if cmd else "other"
    if kind == "skip":
        return execute(cmd)
    try:
        fd, path = tempfile.mkstemp(prefix=PREFIX, suffix=".log")
    except OSError:  # 存不了原文就不瘦身
        return execute(cmd or ["cat"])
    keep = False
    try:
        with os.fdopen(fd, "wb") as f:
            if cmd:
                rc = capture(cmd, f)
            else:
                shutil.copyfileobj(sys.stdin.buffer, f)
                rc = 0
        keep = finish(path, kind if rc == 0 else None, mode)
    except OSError as e:
        rc = cannot_run(cmd or ["stdin"], e)
    finally:
        rotate() if keep else remove([path])
    return rc


if __name__ == "__main__":
    sys.exit(main())
