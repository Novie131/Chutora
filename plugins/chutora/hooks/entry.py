"""hook 訊息裡要給使用者看的入口指令名稱（依安裝方式不同）。"""
import os


def is_cowork():
    return os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("remote_cowork")


def hub(sub=""):
    """給使用者看的入口指令名稱（邏輯同 chutora.py 的 hub()）：外掛安裝（CLAUDE_PLUGIN_ROOT 有值，
    Cowork 除外）/chutora:chutora、其餘（Cowork、install.sh）/chutora。"""
    base = "/chutora:chutora" if (os.environ.get("CLAUDE_PLUGIN_ROOT") and not is_cowork()) else "/chutora"
    return f"{base} {sub}".rstrip()
