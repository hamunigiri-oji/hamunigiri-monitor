import json
import os

import requests

URL = "https://amzn.asia/d/05OyGt1S"
NAME = "はむにぎり マスコット(Amazon)"
STATE_FILE = "state.json"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
        "Mobile/15E148 Safari/604.1"
    ),
    "Accept-Language": "ja-JP,ja;q=0.9",
}


def send_line(text):
    r = requests.post(
        "https://api.line.me/v2/bot/message/push",
        headers={"Authorization": "Bearer " + os.environ["LINE_TOKEN"]},
        json={
            "to": os.environ["LINE_USER_ID"],
            "messages": [{"type": "text", "text": text}],
        },
        timeout=30,
    )
    print("LINE:", r.status_code, r.text)
    r.raise_for_status()


def check_amazon():
    r = requests.get(URL, headers=HEADERS, timeout=30, allow_redirects=True)
    html = r.text
    if r.status_code != 200:
        return "unknown"
    if "captcha" in html.lower() or "ロボットではありません" in html:
        return "unknown"
    if 'id="add-to-cart-button"' in html:
        return "in"
    if "現在在庫切れです" in html or "在庫切れ" in html:
        return "out"
    return "unknown"


def main():
    if os.environ.get("TEST") == "true":
        send_line("テスト通知です。LINEにつながりました!")
        return

    status = check_amazon()
    print("Amazon status:", status)

    state = {}
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            state = json.load(f)

    if status == "in" and state.get("amazon") != "in":
        send_line(f"【入荷・在庫あり】{NAME}\n{URL}")

    if status != "unknown":
        state["amazon"] = status
        with open(STATE_FILE, "w") as f:
            json.dump(state, f)


if __name__ == "__main__":
    main()
