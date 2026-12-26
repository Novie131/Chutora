"""記住使用者同意過哪些步驟。"""
import hashlib
import json
import os


def record_path(root):
    return os.path.join(root, ".runbook", "approved.jsonl")


def step_key(argv):
    return hashlib.sha256(json.dumps(argv).encode("utf-8")).hexdigest()


def is_approved(root, argv):
    path = record_path(root)
    if not os.path.isfile(path):
        return False
    key = step_key(argv)
    with open(path, encoding="utf-8") as handle:
        return any(json.loads(line).get("key") == key for line in handle if line.strip())


def remember(root, argv):
    path = record_path(root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"key": step_key(argv), "argv": argv}) + "\n")
