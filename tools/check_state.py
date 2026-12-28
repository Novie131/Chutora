"""收工檢查的狀態與紀錄：每個 session 一個檔，放在專案外面。只被 check.py 使用。

  sessions/<id>.json    目前還沒結案的那件事
  sessions/<id>.edited  這一輪有沒有用編輯工具改過專案裡的檔
  records/<id>-<n>.json 每件事一筆
"""
import glob
import json
import os
import sys
import time

from check_run import Bad

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))),
                                "plugins", "chutora", "hooks"))
from core import paths  # noqa: E402

NEW_CASE = {
    "id": 0, "repo": "", "base_tree": "", "base_head": "", "quiet_tree": "",
    "prompts": [], "form": None, "form_late": False, "form_bounced": False, "failed": False, "attempt": 0,
    "last_tree": "", "remaining": "", "baseline": [], "ignored": [], "hits": [], "notes": [],
    "picked": [],  # 全套跑不完時指定只跑的檔，各帶開工時跑的結果
    "pinned": [],  # 指定過的檔名（含退回單裡合格的），重填只能加
    "missing_old_rejected": 0, "form_rejected": 0, "refills": 0,
    "bounced": False, "check_bounced": False, "bounced_on_run": False, "fixed_after_bounce": None,
    "old_tried": False,  # 這件事填過舊值（不管那次收了沒）
    "names_told": [],  # 提醒過「這個名稱會留著」的
    "unscanned": "",  # 點名卻沒掃的提醒，收工結果第二行
}
NEW_SESSION = {"turn": 0, "next_case": 0, "told": False, "unavailable": None, "bounced_turn": None, "case": None}


def filled(defaults, data):
    """缺的欄位補預設值；型別對不上就當整個檔壞掉。"""
    out = json.loads(json.dumps(defaults))
    for key, value in data.items():
        if key in out and out[key] is not None and type(value) is not type(out[key]):
            raise ValueError("欄位 {} 的型別不對".format(key))
        out[key] = value
    return out


def parse_session(raw):
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("不是 JSON 物件")
    session = filled(NEW_SESSION, data)
    if session["case"] is not None:
        if not isinstance(session["case"], dict):
            raise ValueError("欄位 case 的型別不對")
        session["case"] = filled(NEW_CASE, session["case"])
    return session


def new_session():
    return json.loads(json.dumps(NEW_SESSION))


def new_case(session):
    session["next_case"] += 1
    case = json.loads(json.dumps(NEW_CASE))
    case["id"] = session["next_case"]
    return case


def safe_id(session_id):
    kept = "".join(c if c.isascii() and (c.isalnum() or c in "._-") else "_" for c in session_id)
    return kept[:100].strip(".") or "unknown"


def write_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = "{}.{}.tmp".format(path, os.getpid())
        with open(tmp, "w", encoding="utf-8", errors="replace") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        os.replace(tmp, path)
    except OSError as e:
        raise Bad("寫不了 {}：{}".format(path, e))


def state_dir():
    return os.environ.get("CHUTORA_CHECK_DIR") or os.path.join(paths.conf_dir(), "check")


def records():
    out = []
    for path in sorted(glob.glob(os.path.join(glob.escape(state_dir()), "records", "*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            out.append(data)
    return out


class Store:
    """一個 session 的狀態。"""

    def __init__(self, session_id):
        self.id = session_id
        self.path = os.path.join(state_dir(), "sessions", safe_id(session_id) + ".json")
        self.marker = self.path[:-len(".json")] + ".edited"

    def load(self):
        """回傳 (狀態, 壞掉的原因或 None)。壞掉的檔移到旁邊，從空的開始。"""
        try:
            with open(self.path, encoding="utf-8") as f:
                return parse_session(f.read()), None
        except FileNotFoundError:
            return new_session(), None
        except OSError as e:
            return new_session(), "讀不了狀態檔 {}：{}".format(self.path, e)
        except ValueError as e:
            aside = self.path + ".broken"
            try:
                os.replace(self.path, aside)
            except OSError:
                pass
            return new_session(), "狀態檔壞掉（{}），已移到 {}".format(e, aside)

    def peek(self):
        """只看，不動任何檔。"""
        try:
            with open(self.path, encoding="utf-8") as f:
                return parse_session(f.read())
        except (OSError, ValueError):
            return None

    def save(self, session):
        write_json(self.path, session)

    def mark_edited(self):
        try:
            os.makedirs(os.path.dirname(self.marker), exist_ok=True)
            open(self.marker, "a").close()
        except OSError:
            pass

    def clear_edited(self):
        try:
            os.remove(self.marker)
        except OSError:
            pass

    def edited(self):
        return os.path.exists(self.marker)

    def record(self, case, result, changed_code):
        """這件事目前的一筆紀錄；要在改動 session 之前先做好。"""
        keys = ("form_late", "attempt", "bounced", "check_bounced", "bounced_on_run", "fixed_after_bounce",
                "missing_old_rejected", "form_rejected", "refills", "hits")
        out = {"session": self.id, "id": case["id"], "time": time.strftime("%Y-%m-%d %H:%M"),
               "had_form": case["form"] is not None, "changed_code": changed_code, "result": result}
        out.update((k, case[k]) for k in keys)
        out["late_form"] = out.pop("form_late")
        out["only_tests"] = [p["file"] for p in case["picked"]]
        return json.loads(json.dumps(out))

    def write_record(self, record):
        name = "{}-{:04d}.json".format(safe_id(self.id), record["id"])
        write_json(os.path.join(state_dir(), "records", name), record)
