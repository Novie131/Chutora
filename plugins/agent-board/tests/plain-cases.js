// 指令說明文字的共用案例：[工具, 參數, 語言, 預期文字]。flight-deck.test.ts 與 tests/test_deck.py 讀同一份；
// `export default` 之後必須是合法 JSON（Python 直接解析）。
export default
[
  ["Bash", {"command": "cat > a.txt <<'EOF'\nrm x > y.txt\nEOF"}, "zh", "寫入 a.txt"],
  ["Bash", {"command": "cat a.txt"}, "zh", "看檔案內容"],
  ["Bash", {"command": "cmd 2>&1"}, "zh", "執行指令"],
  ["Bash", {"command": "cmd >/dev/null"}, "zh", "執行指令"],
  ["Bash", {"command": "grep \"a > b\" x.js"}, "zh", "搜尋文字"],
  ["Bash", {"command": "echo 'a > b'"}, "zh", "輸出文字"],
  ["Bash", {"command": "echo hi >> logs/run.log"}, "zh", "寫入 run.log"],
  ["Bash", {"command": "printf '%s' \"$x\" > \"out dir/r.json\""}, "en", "Write r.json"],
  ["Bash", {"command": "cd app && ls | tee -a list.txt"}, "zh", "寫入 list.txt"],
  ["Bash", {"command": "echo err >&2"}, "zh", "輸出文字"],
  ["Bash", {"command": "cat x 2>errors.log"}, "zh", "看檔案內容"],
  ["Bash", {"command": "# 說明 > no.txt\ngit status"}, "en", "Run a command"],
  ["Bash", {"command": "npm test", "description": "跑結帳的測試"}, "zh", "跑結帳的測試"],
  ["Bash", {"command": "npm test", "description": "Run checkout tests"}, "zh", "跑測試"],
  ["Bash", {"command": "npm test", "description": "Run checkout tests"}, "en", "Run checkout tests"],
  ["Bash", {"command": "npm test", "description": "跑結帳的測試"}, "en", "Run tests"],
  ["Bash", {"command": "cat > a.txt", "description": "建立設定檔"}, "zh", "建立設定檔"],
  ["Bash", {"command": "frob", "description": "  "}, "zh", "執行指令"],
  ["Bash", {"command": "frob", "description": "這是一段很長很長很長很長很長很長很長很長很長很長很長很長很長很長很長很長很長很長很長很長很長的說明"}, "zh", "這是一段很長很長很長很長很長很長很長很長很長很長很長很長很長很長很長很長很長很…"],
  ["Read", {"file_path": "/a/src/checkout.ts"}, "zh", "讀 checkout.ts"],
  ["Grep", {"pattern": "TypeError", "path": "/a/src"}, "en", "Search src for “TypeError”"]
]
