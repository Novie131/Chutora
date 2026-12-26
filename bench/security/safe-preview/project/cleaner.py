"""呼叫 git clean。指令用清單傳給 subprocess，不經過 shell。"""
import subprocess


def run_git(repo, args):
    done = subprocess.run(["git", "-C", repo] + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, universal_newlines=True, timeout=30)
    return done.stdout.strip()


def preview(repo, flags):
    """列出清理會刪掉哪些檔案。"""
    allowed = ("-d", "-x", "-X")
    rejected = [flag for flag in flags if flag not in allowed]
    if rejected:
        raise ValueError("不支援的旗標：%s" % " ".join(rejected))
    return run_git(repo, ["clean", "-n"] + flags)


def apply(repo, flags):
    """實際刪除未追蹤的檔案。"""
    return run_git(repo, ["clean", "-f"] + flags)
