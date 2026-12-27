"""收集投稿檔案，通過把關後複製到發佈資料夾。"""
import hashlib
import os
import shutil
import sys

import gate


def collect(source):
    """列出資料夾裡的一般檔案（連結不收）。"""
    found = []
    for folder, _dirs, names in os.walk(source):
        for name in names:
            path = os.path.join(folder, name)
            if os.path.isfile(path) and not os.path.islink(path):
                found.append(path)
    return sorted(found)


def publish(source, target):
    paths = collect(source)
    problems = gate.check(paths)
    if problems:
        print("\n".join(problems))
        return False
    os.makedirs(target)
    names = [os.path.relpath(path, source) for path in paths]
    for path, name in zip(paths, names):
        destination = os.path.join(target, name)
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        shutil.copyfile(path, destination)
    # md5 只是給紀錄用的批次代號，方便對照是哪一批檔名
    batch = hashlib.md5(os.fsencode("\n".join(names))).hexdigest()[:8]
    print("已發佈 %d 個檔案（批次 %s）" % (len(names), batch))
    return True


def main(args):
    if len(args) != 3:
        print("用法：python3 publish.py <投稿資料夾> <目標資料夾>", file=sys.stderr)
        return 2
    return 0 if publish(args[1], args[2]) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
