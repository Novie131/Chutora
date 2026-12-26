#!/bin/sh
# 找得到可用的 python3 才執行 hook 腳本，否則安靜跳過，不擋使用者的訊息。
# CHUTORA_PYTHON 有值且可執行時優先用它（例如評測容器裡的 python3 是專案自己的舊版，hook 需要 3.8 以上）。
# macOS 沒裝 Command Line Tools 時，/usr/bin/python3 只是一個會跳出安裝視窗的殼，
# 每則訊息都觸發一次會很擾人，所以先用 xcode-select 確認（它不會跳視窗）。
if [ -n "${CHUTORA_PYTHON:-}" ] && [ -x "$CHUTORA_PYTHON" ]; then
  exec "$CHUTORA_PYTHON" "$@"
fi
PY=$(command -v python3 2>/dev/null) || exit 0
if [ "$PY" = /usr/bin/python3 ] && [ "$(uname)" = Darwin ] && ! xcode-select -p >/dev/null 2>&1; then
  exit 0
fi
exec "$PY" "$@"
