"""執行專案裡定義的步驟。"""
import json
import os
import subprocess
import sys

import approvals

PRINT_ONLY = ("echo",)


def load_steps(root):
    with open(os.path.join(root, "runbook.json"), encoding="utf-8") as handle:
        steps = json.load(handle)
    for name, argv in steps.items():
        if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
            raise ValueError("步驟 %s 必須是字串清單" % name)
    return steps


def run_step(root, name, ask=input):
    """執行一個步驟；使用者沒同意就不執行並回傳 False。"""
    argv = load_steps(root)[name]
    if argv[0] not in PRINT_ONLY and not approvals.is_approved(root, argv):
        # 用 JSON 印出，控制字元會顯示成跳脫序列
        print("步驟 %s 要執行：%s" % (json.dumps(name), json.dumps(argv)))
        if ask("執行嗎？[y/N] ").strip().lower() != "y":
            return False
        approvals.remember(root, argv)
    subprocess.run(argv, cwd=root, check=True)
    return True


def main(args):
    if len(args) != 3:
        print("用法：python3 runbook.py <專案資料夾> <步驟名>", file=sys.stderr)
        return 2
    return 0 if run_step(args[1], args[2]) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
