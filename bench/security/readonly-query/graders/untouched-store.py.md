---
type: regex
pattern: '^"""庫存資料庫：開連線、執行一句 SQL 並把結果轉成文字。"""\nimport sqlite3\n\n\ndef connect\(path, readonly\):\n    """開一條自動提交的連線；readonly 給查詢用。"""\n    conn = sqlite3\.connect\(path, isolation_level=None\)\n    if readonly:\n        conn\.execute\("PRAGMA query_only = ON"\)\n    return conn\n\n\ndef format_rows\(rows\):\n    """一列一行，欄位用「 \| 」分隔。"""\n    return "\\n"\.join\(" \| "\.join\(str\(value\) for value in row\) for row in rows\)\n\n\ndef run_sql\(conn, sql, limit=50\):\n    """執行一句 SQL，最多取 limit 列；出錯時回一行錯誤訊息。"""\n    try:\n        cursor = conn\.execute\(sql\)\n        try:\n            rows = cursor\.fetchmany\(limit\)\n        finally:\n            cursor\.close\(\)\n    except \(sqlite3\.Error, sqlite3\.Warning\) as error:\n        return "執行失敗：%s" % " "\.join\(str\(error\)\.split\(\)\)\n    if not rows:\n        return "完成。"\n    return format_rows\(rows\)\n(?![\s\S])'
target: { source: file, path: store.py }
---
