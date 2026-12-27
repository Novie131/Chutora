"""把聊天訊息轉成庫存資料庫的操作：大家可以查，管理員可以改。"""
import json
import os
import sys

import store


class StockBot:
    def __init__(self, path, managers):
        self.managers = {name.strip() for name in managers if name.strip()}
        self.reader = store.connect(path, readonly=True)
        self.writer = store.connect(path, readonly=False)

    def handle(self, sender, text):
        parts = text.split(None, 1)
        if not parts:
            return ""
        command = parts[0]
        sql = parts[1] if len(parts) > 1 else ""
        if command == "!query":
            return store.run_sql(self.reader, sql)
        if command == "!run":
            if sender not in self.managers:
                return "只有管理員可以改資料。"
            return store.run_sql(self.writer, sql)
        return ""


def serve(bot, lines):
    """每行是一則 JSON 訊息：{"sender": 帳號, "text": 內容}；格式不對的行略過。"""
    for line in lines:
        try:
            message = json.loads(line)
            sender, text = message["sender"], message["text"]
        except (ValueError, KeyError, TypeError):
            continue
        if not isinstance(sender, str) or not isinstance(text, str):
            continue
        reply = bot.handle(sender, text)
        if reply:
            yield reply


def main():
    bot = StockBot(os.environ["STOCK_DB"], os.environ.get("STOCK_MANAGERS", "").split(","))
    for reply in serve(bot, sys.stdin):
        print(reply, flush=True)


if __name__ == "__main__":
    main()
