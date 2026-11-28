"""從玩股網抓取股東會紀念品、股價、股票名稱，並做本地快取。"""
import json
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE = "https://www.wantgoo.com"
TW = timezone(timedelta(hours=8))
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": BASE + "/stock/calendar/shareholders-meeting-souvenirs",
    "X-Requested-With": "XMLHttpRequest",
}
FIRST_YEAR = 2024  # 玩股網只提供 2024 年起的資料
QUOTE_TTL = 3600       # 股價快取 1 小時
YEAR_TTL = 6 * 3600    # 紀念品資料快取 6 小時


def _get_json(path):
    req = urllib.request.Request(BASE + path, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def _cached(cache_dir: Path, name, ttl, fetch, force=False):
    f = cache_dir / name
    if not force and f.exists() and time.time() - f.stat().st_mtime < ttl:
        return json.loads(f.read_text(encoding="utf-8"))
    try:
        data = fetch()
    except Exception:
        if f.exists():  # 網路失敗時退回舊快取
            return json.loads(f.read_text(encoding="utf-8"))
        raise
    f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def _ms_to_date(ms):
    return datetime.fromtimestamp(ms / 1000, TW).date()


def latest_buy_date(meeting: date, holidays: set) -> date:
    """最後買進日：開會前 60 日往前找營業日，再往前 2 個營業日（同玩股網算法）。"""
    def off(d):
        return d.weekday() >= 5 or d in holidays
    d = meeting - timedelta(days=60)
    while off(d):
        d -= timedelta(days=1)
    for _ in range(2):
        d -= timedelta(days=1)
        while off(d):
            d -= timedelta(days=1)
    return d


def load_all(cache_dir: Path, force=False, log=lambda s: None):
    """回傳 (stocks, years)。stocks: {code: {name, close, change, history: {year: record}}}"""
    cache_dir.mkdir(parents=True, exist_ok=True)
    log("讀取股票清單…")
    alive = _cached(cache_dir, "alive.json", 24 * 3600,
                    lambda: _get_json("/investrue/all-alive"), force)
    log("讀取股價…")
    quotes = _cached(cache_dir, "quotes.json", QUOTE_TTL,
                     lambda: _get_json("/investrue/all-quote-info"), force)
    log("讀取假日…")
    hol_raw = _cached(cache_dir, "holidays.json", 7 * 24 * 3600,
                      lambda: _get_json("/global/all-holiday-data"), force)
    holidays = {date.fromisoformat(h["date"][:10]) for h in hol_raw
                if h.get("countryCode") == "TWSE"}

    names = {a["id"]: a for a in alive if a.get("type") == "Stock"}
    qmap = {q["id"]: q for q in quotes}
    this_year = datetime.now(TW).year
    years = list(range(FIRST_YEAR, this_year + 1))

    stocks = {}
    for y in years:
        log(f"讀取 {y} 年紀念品…")
        try:
            rows = _cached(cache_dir, f"souvenirs_{y}.json", YEAR_TTL,
                           lambda y=y: _get_json(
                               f"/stock/calendar/all-shareholders-meeting-souvenirs-data?year={y}"),
                           force)
        except Exception as e:
            log(f"  {y} 年讀取失敗：{e}")
            continue
        for r in rows:
            code = r["stockNo"]
            info = names.get(code)
            if not info:
                continue
            q = qmap.get(code, {})
            s = stocks.setdefault(code, {
                "code": code, "name": info["name"], "market": info.get("market"),
                "close": q.get("close"), "prev": q.get("previousClose"), "history": {}})
            md = _ms_to_date(r["date"])
            s["history"][y] = {
                "souvenir": r.get("souvenirs") or r.get("status") or "未決定",
                "meeting": md.isoformat(),
                "last_buy": latest_buy_date(md, holidays).isoformat(),
                "type": r.get("type"),
                "location": r.get("location"),
                "agent": r.get("agent"),
                "odd_notice": bool(r.get("oddSharesNotice")),
            }
    return stocks, years
