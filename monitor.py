import json
import os
from urllib.parse import quote

import requests

AMAZON_URL = "https://amzn.asia/d/05OyGt1S"
AMAZON_NAME = "はむにぎり マスコット(Amazon)"
LIV_JSON_URL = "https://livheart.jp/collections/hamunigiri/products.json?limit=250"
LIV_PRODUCT_BASE = "https://livheart.jp/products/"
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
            "messages": [{"type": "text", "text": text[:4900]}],
        },
        timeout=30,
    )
    print("LINE:", r.status_code, r.text)
    r.raise_for_status()


# ---------- Amazon ----------
def check_amazon():
    """戻り値: 'in'(買える) / 'out'(在庫切れ) / 'unknown'(判定できない)"""
    r = requests.get(AMAZON_URL, headers=HEADERS, timeout=30, allow_redirects=True)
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


def watch_amazon(state):
    status = check_amazon()
    print("Amazon status:", status)
    if status == "in" and state.get("amazon") != "in":
        send_line(f"【入荷・在庫あり】{AMAZON_NAME}\n{AMAZON_URL}")
    if status != "unknown":
        state["amazon"] = status


# ---------- りぶはあと公式オンラインストア ----------
def check_livheart():
    """はむにぎりの商品一覧を {handle: {title, available}} で返す。失敗したらNone"""
    r = requests.get(LIV_JSON_URL, headers=HEADERS, timeout=30)
    if r.status_code != 200:
        return None
    try:
        data = r.json()
    except ValueError:
        return None
    items = {}
    for p in data.get("products", []):
        items[p["handle"]] = {
            "title": p["title"],
            "available": any(v.get("available") for v in p.get("variants", [])),
        }
    return items


def product_url(handle):
    return LIV_PRODUCT_BASE + quote(handle, safe="%")


def watch_livheart(state):
    items = check_livheart()
    print("LIVHEART items:", None if items is None else len(items))
    if not items:
        return
    prev = state.get("livheart")
    msgs = []
    if prev is None:
        avail = [
            f"{v['title']}\n{product_url(h)}"
            for h, v in items.items()
            if v["available"]
        ]
        if avail:
            msgs.append("【りぶはあと公式】現在在庫あり\n" + "\n\n".join(avail))
    else:
        for h, v in items.items():
            if h not in prev:
                msgs.append(f"【新商品】{v['title']}\n{product_url(h)}")
            elif v["available"] and not prev[h]["available"]:
                msgs.append(f"【入荷・在庫あり】{v['title']}\n{product_url(h)}")
    if msgs:
        send_line("\n\n".join(msgs))
    state["livheart"] = items


# ---------- 実行 ----------
def main():
    if os.environ.get("TEST") == "true":
        send_line("テスト通知です。LINEにつながりました!")
        return

    state = {}
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            state = json.load(f)

    for fn in (watch_amazon, watch_livheart):
        try:
            fn(state)
        except Exception as e:
            print("ERROR in", fn.__name__, ":", repr(e))

    with open(STATE_FILE, "w") as f:
        json.dump(state, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
