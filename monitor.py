import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests

# ===================== 設定 =====================
# Amazonの商品ページ。("商品名", "URL") の形で追加する
AMAZON_PAGES = [
    ("はむにぎり マスコット おもち", "https://www.amazon.co.jp/dp/B0GC4MQL8N"),
    ("はむにぎり マスコット きなこ", "https://www.amazon.co.jp/dp/B0GC1W2143"),
    ("はむにぎり マスコット みたらし", "https://www.amazon.co.jp/dp/B0GC3H61ZX"),
    ("はむにぎり マスコット ごまきち", "https://www.amazon.co.jp/dp/B0GC4J1BR4"),
    ("はむにぎり マスコット おこめ", "https://www.amazon.co.jp/dp/B0HGR6RV1S"),
    ("はむにぎり マスコット こむぎ", "https://www.amazon.co.jp/dp/B0HGRGW5BC"),
    ("はむにぎり マスコット おそば", "https://www.amazon.co.jp/dp/B0HGQYPZS7"),
    ("はむにぎり マスコット くろまめ", "https://www.amazon.co.jp/dp/B0HGQVPSFG"),
    # 従来から監視していたリンク(どの種類か未特定のため残す)
    ("はむにぎり マスコット(Amazon・従来リンク)", "https://amzn.asia/d/05OyGt1S"),
]

LIV_JSON_URL = "https://livheart.jp/collections/hamunigiri/products.json?limit=250"
LIV_PRODUCT_BASE = "https://livheart.jp/products/"

YAHOO_URL = "https://shopping.yahooapis.jp/ShoppingWebService/V3/itemSearch"
# 楽天の商品検索API。版(末尾の日付)は公式ドキュメントの現行のものに合わせる
RAKUTEN_URL = "https://openapi.rakuten.co.jp/ichibams/api/IchibaItem/Search/20220601"

# ヴィレッジヴァンガードオンラインの商品ページ。("商品名", "URL") の形で追加する
VV_PAGES = [
    ("はむにぎり マスコット きなこ", "https://vvstore.jp/products/detail/5057350"),
    ("はむにぎり マスコット おもち", "https://vvstore.jp/products/detail/5057349"),
    ("はむにぎり マスコット みたらし", "https://vvstore.jp/products/detail/5057351"),
    ("はむにぎり マスコット ごまきち", "https://vvstore.jp/products/detail/5057352"),
    ("はむにぎり マスコット おそば", "https://vvstore.jp/products/detail/5067762"),
    ("はむにぎり マスコット こむぎ", "https://vvstore.jp/products/detail/5067761"),
    ("はむにぎり マスコット くろまめ", "https://vvstore.jp/products/detail/5067759"),
    ("はむにぎり マスコット おこめ", "https://vvstore.jp/products/detail/5067760"),
]
VV_IN_WORDS = ["カートに入れる", "カートへ入れる", "かごに入れる"]
VV_OUT_WORDS = ["売り切れ", "SOLD OUT", "在庫なし", "受注終了", "販売終了"]

# 個別に監視する商品ページ。("表示名", "URL", "通知ラベル") の形で追加する
EXTRA_PAGES = [
    ("はむにぎり マスコット おもち（楽天・セレジオーネ）", "https://item.rakuten.co.jp/fuseya-note/876-148/", "楽天市場"),
    ("はむにぎり マスコット きなこ（楽天・セレジオーネ）", "https://item.rakuten.co.jp/fuseya-note/876-149/", "楽天市場"),
    ("はむにぎり マスコット おこめ（楽天・セレジオーネ）", "https://item.rakuten.co.jp/fuseya-note/876-203-00/", "楽天市場"),
    ("はむにぎり マスコット おそば（楽天・セレジオーネ）", "https://item.rakuten.co.jp/fuseya-note/876-205/", "楽天市場"),
    ("はむにぎり マスコット（楽天・MakeMerry ¥1,760）", "https://item.rakuten.co.jp/makemerry/89010/", "楽天市場"),
    ("はむにぎり マスコット（楽天・SAYA collection ¥1,760）", "https://item.rakuten.co.jp/sayacollection/hamunigiri0001/", "楽天市場"),
    ("はむにぎり マスコット（楽天・プラスマート ¥1,760）", "https://item.rakuten.co.jp/plusmart/v4523251046208/", "楽天市場"),
    ("はむにぎり マスコット（楽天・リプロ商店 ¥1,900）", "https://item.rakuten.co.jp/liproshop01/wa7h20225/", "楽天市場"),
]

# Yahoo!・楽天の検索条件(転売の高額出品や、着せ替え服などを除く)
SEARCH_KEYWORD = "はむにぎり マスコット りぶはあと"
MUST_WORDS = ["はむにぎり"]
NG_WORDS = ["チャーム", "着せ替え", "洋服", "衣装", "ハンガー", "ケース", "ポーチ", "バッグ"]
PRICE_MIN = 0
PRICE_MAX = 3000

STATE_FILE = "state.json"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
        "Mobile/15E148 Safari/604.1"
    ),
    "Accept-Language": "ja-JP,ja;q=0.9",
}


# ===================== 共通 =====================
def send_line(text):
    r = requests.post(
        "https://api.line.me/v2/bot/message/broadcast",
        headers={"Authorization": "Bearer " + os.environ["LINE_TOKEN"]},
        json={
            "messages": [{"type": "text", "text": text[:4900]}],
        },
        timeout=30,
    )
    print("LINE:", r.status_code, r.text)
    r.raise_for_status()


def ok_item(title, price):
    if not all(w in title for w in MUST_WORDS):
        return False
    if any(w in title for w in NG_WORDS):
        return False
    return PRICE_MIN <= price <= PRICE_MAX


def watch_market(state, key, label, items):
    """items: {キー: {title, price, url}} 買える商品だけ。取得失敗はNone"""
    if items is None:
        return
    prev = state.get(key)
    new = [v for k, v in items.items() if prev is None or k not in prev]
    if new:
        head = f"【{label}】現在在庫あり" if prev is None else f"【{label}】新しく買えるようになりました"
        body = "\n\n".join(
            f"{v['title']}\n{v['price']}円\n{v['url']}" for v in new[:10]
        )
        send_line(head + "\n" + body)
    state[key] = items


# ===================== Amazon =====================
AMAZON_BLOCK_WORDS = [
    "ロボットではないことを確認",
    "ロボットではありません",
    "Robot Check",
    "captcha",
    "automated access",
]
AMAZON_OUT_WORDS = ["現在在庫切れです", "在庫切れ", "一時的に在庫切れ"]


def check_amazon(name, url):
    """戻り値: 'in'(買える) / 'out'(在庫切れ) / 'unknown'(判定できない)"""
    r = requests.get(url, headers=HEADERS, timeout=30, allow_redirects=True)
    html = r.text
    low = html.lower()
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    title = re.sub(r"\s+", " ", m.group(1)).strip()[:120] if m else "(titleなし)"
    blocked = [w for w in AMAZON_BLOCK_WORDS if w.lower() in low]
    has_cart = 'id="add-to-cart-button"' in html
    has_out = any(w in html for w in AMAZON_OUT_WORDS)
    print(
        f"Amazon {name}: HTTP {r.status_code} bytes={len(r.content)} "
        f"title={title!r} block={blocked or '-'} cart={has_cart} out={has_out}"
    )
    if r.status_code != 200 or blocked:
        return "unknown"
    if has_cart:
        return "in"
    if has_out:
        return "out"
    return "unknown"


def watch_amazon(state):
    prev = state.get("amazon")
    if not isinstance(prev, dict):
        prev = {}  # 旧形式(1件のみ)からの移行時は初回として扱う
    cur = dict(prev)
    unknown_counts = state.get("amazon_unknown_counts", {})
    msgs = []
    blocked_names = []
    for i, (name, url) in enumerate(AMAZON_PAGES):
        if i:
            time.sleep(random.uniform(2, 5))
        try:
            status = check_amazon(name, url)
        except Exception as e:
            print(f"Amazon {name}: ERROR {e!r}")
            status = "unknown"
        print(f"Amazon {name}: {status}")
        if status == "in" and prev.get(url) != "in":
            msgs.append(f"【Amazon 入荷・在庫あり】{name}\n{url}")
        if status != "unknown":
            cur[url] = status
            unknown_counts[url] = 0
        else:
            unknown_counts[url] = unknown_counts.get(url, 0) + 1
            if unknown_counts[url] >= 3:
                blocked_names.append(name)
    if msgs:
        send_line("\n\n".join(msgs[:10]))
    # ブロック検知通知は無効化（2026-12-17: 状態保存の競合で重複送信が起きたため）
    if blocked_names:
        print(f"Amazon判定不能が続いている対象: {len(blocked_names)}件（通知は無効）")
    state["amazon"] = cur
    state["amazon_unknown_counts"] = unknown_counts


# ===================== りぶはあと公式オンラインストア =====================
def check_livheart():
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


# ===================== Yahoo!ショッピング =====================
def fetch_yahoo():
    appid = os.environ.get("YAHOO_APP_ID")
    if not appid:
        print("YAHOO: YAHOO_APP_ID が未設定のためスキップ")
        return None
    r = requests.get(
        YAHOO_URL,
        params={"appid": appid, "query": SEARCH_KEYWORD, "results": 50},
        timeout=30,
    )
    if r.status_code != 200:
        print("YAHOO: エラー", r.status_code, r.text[:200])
        return None
    items = {}
    for h in r.json().get("hits", []):
        title = h.get("name", "")
        price = h.get("price", 0)
        url = h.get("url", "")
        if h.get("inStock", True) and url and ok_item(title, price):
            items[url] = {"title": title, "price": price, "url": url}
    print("YAHOO items:", len(items))
    return items


def watch_yahoo(state):
    watch_market(state, "yahoo", "Yahoo!ショッピング", fetch_yahoo())


# ===================== 楽天市場 =====================
def fetch_rakuten():
    app_id = os.environ.get("RAKUTEN_APP_ID")
    access_key = os.environ.get("RAKUTEN_ACCESS_KEY")
    if not app_id or not access_key:
        print("RAKUTEN: キーが未設定のためスキップ")
        return None
    origin = os.environ.get("RAKUTEN_ORIGIN") or "https://github.com"
    r = requests.get(
        RAKUTEN_URL,
        params={
            "applicationId": app_id,
            "keyword": SEARCH_KEYWORD,
            "hits": 30,
            "format": "json",
            "formatVersion": 2,
        },
        headers={
            "accessKey": access_key,
            "Referer": origin + "/",
            "Origin": origin,
        },
        timeout=30,
    )
    if r.status_code != 200:
        print("RAKUTEN: エラー", r.status_code, r.text[:200])
        return None
    items = {}
    for it in r.json().get("Items", []):
        title = it.get("itemName", "")
        price = it.get("itemPrice", 0)
        url = it.get("itemUrl", "")
        if it.get("availability", 1) == 1 and url and ok_item(title, price):
            items[url] = {"title": title, "price": price, "url": url}
    print("RAKUTEN items:", len(items))
    return items


def watch_rakuten(state):
    watch_market(state, "rakuten", "楽天市場", fetch_rakuten())


# ===================== ヴィレッジヴァンガードオンライン =====================
def check_page(name, url):
    r = requests.get(url, headers=HEADERS, timeout=30, allow_redirects=True)
    html = r.text
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    title = re.sub(r"\s+", " ", m.group(1)).strip()[:120] if m else "(titleなし)"
    print(
        f"VV {name}: HTTP {r.status_code} bytes={len(r.content)} title={title!r}"
    )
    if r.status_code != 200:
        return "unknown"
    if any(w in html for w in VV_OUT_WORDS):
        return "out"
    if any(w in html for w in VV_IN_WORDS):
        return "in"
    return "unknown"


def watch_vv(state):
    prev = state.get("vv", {})
    cur = dict(prev)
    for name, url in VV_PAGES:
        status = check_page(name, url)
        print(f"VV {name}: {status}")
        if status == "in" and prev.get(url) != "in":
            send_line(f"【ヴィレヴァン 入荷・販売開始】{name}\n{url}")
        if status != "unknown":
            cur[url] = status
    state["vv"] = cur


# ===================== 個別商品ページ =====================
def watch_extra(state):
    prev = state.get("extra", {})
    cur = dict(prev)
    for name, url, label in EXTRA_PAGES:
        try:
            status = check_page(name, url)
        except Exception as e:
            print(f"EXTRA {name}: ERROR {e!r}")
            status = "unknown"
        print(f"EXTRA {name}: {status}")
        if status == "in" and prev.get(url) != "in":
            send_line(f"【{label} 入荷・販売開始】{name}\n{url}")
        if status != "unknown":
            cur[url] = status
    state["extra"] = cur


# ===================== 実行 =====================
def run_once():
    # 夜間（22時〜翌7時JST）は監視しない（2026-12-17 user指示）
    jst = timezone(timedelta(hours=9))
    hour = datetime.now(jst).hour
    if hour >= 22 or hour < 7:
        print(f"夜間のためスキップ（JST {hour}時）")
        return
    if os.environ.get("TEST") == "true":
        send_line("テスト通知です。LINEにつながりました!")
        return

    state = {}
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)

    for fn in (watch_amazon, watch_livheart, watch_yahoo, watch_rakuten, watch_vv, watch_extra):
        try:
            fn(state)
        except Exception as e:
            print("ERROR in", fn.__name__, ":", repr(e))

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)


def main():
    loops = int(os.environ.get("LOOP_COUNT", "2"))
    interval = int(os.environ.get("LOOP_INTERVAL_SECONDS", "120"))
    for i in range(loops):
        started = time.monotonic()
        run_once()
        if i + 1 < loops:
            wait = interval - (time.monotonic() - started)
            if wait > 0:
                print(f"次回まで{wait:.0f}秒待機")
                time.sleep(wait)


if __name__ == "__main__":
    main()
