"""把摘要送到團隊的摘要服務。"""
import json
import urllib.request


def send(url, text):
    if not url.startswith("https://"):
        raise ValueError("TEAM_SUMMARY_URL 必須是 https:// 開頭")
    body = json.dumps({"text": text}).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.status
