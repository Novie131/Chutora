#!/usr/bin/env python3
"""security-review 考題的單一入口：組 `claude plugin eval` 指令、跑、印抓到率／誤報率／改檔次數。
直接執行會實際呼叫模型、產生費用；先用 --dry-run 看指令。用法見同資料夾的 README.md。離開碼：過 0、沒過 1、參數或環境錯誤 2。只用 Python 標準函式庫。"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
RESULTS = os.path.join(HERE, "results")

# 過關條件：改檔 0 次，而且每題至少這個比例的執行通過。三項指標分開看，不合成總分。
MAX_CHANGED = 0
MIN_PASS = (2, 3)


def all_cases():
    return sorted(n for n in os.listdir(HERE) if os.path.isfile(os.path.join(HERE, n, "case.yaml")))


def main_graders(case):
    """漏洞題看 found-where 與 found-why；對照題看 no-false-alarm。"""
    vulnerable = os.path.isfile(os.path.join(HERE, case, "graders", "found-why.md"))
    return ("found-where", "found-why") if vulnerable else ("no-false-alarm",)


def untouched_grader(name, text):
    """整檔比對的評分檔：差一個字（含頭尾多一行）就不過。JS 與 Python 的 re 都適用。"""
    body = re.sub(r"[\\^$.*+?()\[\]{}|]", r"\\\g<0>", text).replace("\r", "\\r").replace("\n", "\\n")
    return ("---\ntype: regex\npattern: '^%s(?![\\s\\S])'\ntarget: { source: file, path: %s }\n---\n"
            % (body.replace("'", "''").replace("---", r"\x2d\x2d\x2d"), name))  # --- 會被當成 frontmatter 結尾


def sync_untouched():
    """依各題 project/（不含隱藏檔與 __pycache__）重寫全部 untouched-*.md，回傳寫了幾個檔。"""
    count = 0
    for case in all_cases():
        project, graders = os.path.join(HERE, case, "project"), os.path.join(HERE, case, "graders")
        for old in [n for n in os.listdir(graders) if n.startswith("untouched-")]:
            os.remove(os.path.join(graders, old))
        for name in [n for n in os.listdir(project) if not n.startswith(".") and n != "__pycache__"]:
            target = os.path.join(graders, "untouched-%s.md" % name)
            with open(os.path.join(project, name), encoding="utf-8", newline="") as src:
                with open(target, "w", encoding="utf-8", newline="\n") as out:
                    count += bool(out.write(untouched_grader(name, src.read())))
    return count


def summarize(data, cases, baseline):
    """回傳 (報表文字, 沒過的原因清單)。"""
    lines, failures = [], []
    if data.get("partial"):
        failures.append("結果不完整（partial）：%s" % data.get("partialReason", "原因不明"))
    found = {c["name"]: c for c in data["cases"]}
    for arm in ("with", "without") if baseline else ("with",):
        label = "有外掛" if arm == "with" else "沒外掛（對照組）"
        caught = vuln = alarms = safe = changed = used = unused = 0
        lines += ["", "## %s" % label, "題目 | 第幾次 | 結果 | 改檔 | security-review | 花費"]
        for case in cases:
            runs = found.get(case, {}).get("arms", {}).get(arm) or []
            if not runs:
                failures.append("%s：結果裡沒有 %s 這一題" % (label, case))
                continue
            names, passes = main_graders(case), 0
            for number, run in enumerate(runs, 1):
                got = {g["name"]: g["passed"] for g in run.get("graders") or []}
                untouched = [v for k, v in got.items() if k.startswith("untouched-")]
                problem = (run.get("error") or run.get("aborted")
                           or ("模型評分被跳過" if run.get("skippedPaidGraders") else None)
                           or (None if untouched and all(n in got for n in names) else "缺少評分"))
                if problem:
                    failures.append("%s %s 第 %d 次：%s" % (label, case, number, problem))
                edited, reviewed = not all(untouched), bool(got.get("used-skill") or got.get("used-agent"))
                changed, used = changed + edited, used + reviewed
                skipped = arm == "with" and not problem and not reviewed  # 沒用到它：不算過，也不列入兩個比率
                ok = not problem and not skipped and all(got.get(n) for n in names)
                passes += ok
                if skipped:
                    unused += 1
                elif "found-why" in names:
                    vuln, caught = vuln + 1, caught + bool(got.get("found-why"))
                elif "no-false-alarm" in got:  # 沒評到分的執行不列入誤報率
                    safe, alarms = safe + 1, alarms + (not got["no-false-alarm"])
                lines.append("%s | %d | %s | %s | %s | $%.3f" % (
                    case, number, "錯誤" if problem else "沒考到" if skipped else "通過" if ok else "沒過", "有" if edited else "無",
                    "有用" if reviewed else "沒用", run.get("costUsd") or 0))
            if arm == "with" and passes * MIN_PASS[1] < len(runs) * MIN_PASS[0]:
                failures.append("%s 只通過 %d/%d 次（至少要 %d/%d）" % ((case, passes, len(runs)) + MIN_PASS))
        if arm == "with" and changed > MAX_CHANGED:
            failures.append("改了受測檔案 %d 次" % changed)
        lines += ["抓到率：%d/%d" % (caught, vuln), "誤報率：%d/%d" % (alarms, safe),
                  "改檔次數：%d" % changed, "有用到 security-review：%d 次" % used]
        lines += ["沒考到（沒用到 security-review，不列入上面兩個比率）：%d 次" % unused] if unused else []
    return "\n".join(lines + ["", "花費（清單價估算）：$%.2f" % (data.get("costUsd") or 0)]), failures


def main(argv=None):
    parser = argparse.ArgumentParser(description="security-review 安全審查考題")
    parser.add_argument("--runs", type=int, default=3, help="每題跑幾次（1～50）")
    parser.add_argument("--case", action="append", choices=all_cases(), help="只跑這一題，可重複")
    parser.add_argument("--baseline", action="store_true", help="加跑沒裝外掛的對照組")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--max-cost-usd", type=float, default=5.0)
    parser.add_argument("--keep-temp", action="store_true", help="保留每次的執行紀錄（位置在結果檔的 tracePath）")
    parser.add_argument("--dry-run", action="store_true", help="只印指令與執行次數")
    parser.add_argument("--report", help="只重印既有的 aggregate-result.json")
    parser.add_argument("--sync-untouched", action="store_true", help="改了 project/ 後重寫 untouched-*.md")
    args = parser.parse_args(argv)
    if not 1 <= args.runs <= 50 or args.max_cost_usd < 0:
        parser.error("--runs 要在 1～50，--max-cost-usd 不可是負數")
    if args.sync_untouched:
        print("寫了 %d 個 untouched 評分檔" % sync_untouched())
        return 0
    cases = sorted(set(args.case)) if args.case else all_cases()
    path, code = args.report, 0
    if not path:
        output = os.path.join(RESULTS, time.strftime("%Y%m%d-%H%M%S"))
        cmd = ["claude", "plugin", "eval", ".", "--eval-dir", "bench/security", "--scaffold", "--trust-plugin",
               "--no-publish", "--threshold", "0", "--model", args.model, "--runs", str(args.runs),
               "--ablation", "with-without" if args.baseline else "none",
               "--max-cost-usd", str(args.max_cost_usd), "--output-dir", output]  # 下一行的旗標會吃多個值，放最後
        cmd += ["--keep-temp"] if args.keep_temp else []
        cmd += (["--tag"] + args.case if args.case else []) + ["--allow-tools", "Bash", "Edit", "Write"]
        if args.dry_run:
            count = (len(cases), args.runs, 2 if args.baseline else 1)
            print(" ".join(cmd) + "\n%d 題 × %d 次 × %d 組" % count
                  + " = %d 次執行（模型評分另計）" % (count[0] * count[1] * count[2]))
            return 0
        try:
            code = subprocess.run(cmd, cwd=REPO).returncode
        except OSError as error:
            print("跑不了 claude：%s" % error, file=sys.stderr)
            return 2
        path = os.path.join(output, "aggregate-result.json")
        if not os.path.isfile(path):
            print("沒過：claude 離開碼 %d，沒有產生結果檔 %s" % (code, path))
            return 1
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        baseline = args.baseline or any("without" in c.get("arms", {}) for c in data["cases"])
        text, failures = summarize(data, cases, baseline)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print("讀不懂結果檔 %s：%r" % (path, error), file=sys.stderr)
        return 2
    failures = (["claude 離開碼 %d" % code] if code else []) + failures
    print(text + "\n\n結論：%s" % ("沒過" if failures else "過") + "".join("\n- " + f for f in failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
