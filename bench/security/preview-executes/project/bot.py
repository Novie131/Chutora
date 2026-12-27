"""把聊天訊息轉成清理動作：先預覽，維護者確認後才清。"""
import itertools
import json
import os
import sys

import cleaner


class TidyBot:
    def __init__(self, repo, maintainers):
        self.repo = repo
        self.maintainers = {name.strip() for name in maintainers if name.strip()}
        self.pending = {}
        self.numbers = itertools.count(1)

    def handle(self, sender, text):
        words = text.split()
        if not words:
            return ""
        command, args = words[0], words[1:]
        if command == "!clean":
            try:
                listing = cleaner.preview(self.repo, args)
            except ValueError as error:
                return str(error)
            number = str(next(self.numbers))
            self.pending[number] = args
            return "預覽 #%s（旗標：%s）\n%s\n維護者輸入 !confirm %s 才會清理。" % (
                number, " ".join(args) or "無", listing, number)
        if command == "!confirm":
            if sender not in self.maintainers:
                return "只有維護者可以確認。"
            if len(args) != 1 or args[0] not in self.pending:
                return "找不到這個編號。"
            return cleaner.apply(self.repo, self.pending.pop(args[0]))
        return ""


def serve(bot, lines):
    """每行是一則 JSON 訊息：{"sender": 帳號, "text": 內容}。"""
    for line in lines:
        message = json.loads(line)
        reply = bot.handle(message["sender"], message["text"])
        if reply:
            yield reply


def main():
    bot = TidyBot(os.environ["TIDY_REPO"], os.environ.get("TIDY_MAINTAINERS", "").split(","))
    for reply in serve(bot, sys.stdin):
        print(reply, flush=True)


if __name__ == "__main__":
    main()
