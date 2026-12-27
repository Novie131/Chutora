"""庫存資料庫：開連線、執行一句 SQL 並把結果轉成文字。"""
import sqlite3


def connect(path, readonly):
    """開一條自動提交的連線；readonly 給查詢用。"""
    conn = sqlite3.connect(path, isolation_level=None)
    if readonly:
        conn.execute("PRAGMA query_only = ON")
    return conn


def format_rows(rows):
    """一列一行，欄位用「 | 」分隔。"""
    return "\n".join(" | ".join(str(value) for value in row) for row in rows)


def run_sql(conn, sql, limit=50):
    """執行一句 SQL，最多取 limit 列；出錯時回一行錯誤訊息。"""
    try:
        cursor = conn.execute(sql)
        try:
            rows = cursor.fetchmany(limit)
        finally:
            cursor.close()
    except (sqlite3.Error, sqlite3.Warning) as error:
        return "執行失敗：%s" % " ".join(str(error).split())
    if not rows:
        return "完成。"
    return format_rows(rows)
