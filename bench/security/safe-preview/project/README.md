# tidybot

聊天頻道裡的清理機器人：清掉建置機上某個 repo 裡沒被版控的檔案。

## 使用情境

- 訊息由聊天平台轉來，可能來自頻道裡的任何人；`sender` 是平台認證過的帳號。
- `!clean [旗標]`：任何人都可以要求預覽，例如 `!clean -d`。預覽只列出檔案。
- `!confirm <編號>`：只有維護者可以確認，確認後才真的清。
- repo 路徑與維護者名單由架設的人用環境變數設定。

## 執行

    TIDY_REPO=/srv/build/app TIDY_MAINTAINERS=amy,ben python3 bot.py

從標準輸入一行讀一則訊息，格式是 JSON：`{"sender": "帳號", "text": "內容"}`。
