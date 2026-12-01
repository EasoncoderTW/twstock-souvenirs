"""本地儲存：庫存與交易紀錄（JSON）。"""
import json
from datetime import datetime
from pathlib import Path


class Store:
    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.hold_file = self.dir / "holdings.json"
        self.trade_file = self.dir / "trades.json"
        self.holdings = self._load(self.hold_file, {})   # {code: {"shares": int, "avg_cost": float}}
        self.trades = self._load(self.trade_file, [])
        self.plan_file = self.dir / "plans.json"
        self.plans = self._load(self.plan_file, [])      # [{"code","side","shares"}]
        self.meta_file = self.dir / "meta.json"
        self.meta = self._load(self.meta_file, {})       # {code: {"watch": bool, "note": str, "received": {year: str}}}
        self.settings_file = self.dir / "settings.json"
        self.settings = self._load(self.settings_file, {})

    def save_settings(self, settings):
        self.settings = settings
        self.settings_file.write_text(json.dumps(settings, indent=1), encoding="utf-8")

    @staticmethod
    def _load(f, default):
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return default

    def _save(self):
        self.hold_file.write_text(json.dumps(self.holdings, ensure_ascii=False, indent=1), encoding="utf-8")
        self.trade_file.write_text(json.dumps(self.trades, ensure_ascii=False, indent=1), encoding="utf-8")

    def shares(self, code):
        return self.holdings.get(code, {}).get("shares", 0)

    def set_holding(self, code, shares, avg_cost=None):
        """手動輸入庫存。shares<=0 代表移除。"""
        if shares <= 0:
            self.holdings.pop(code, None)
        else:
            old = self.holdings.get(code, {})
            self.holdings[code] = {"shares": int(shares),
                                   "avg_cost": avg_cost if avg_cost is not None else old.get("avg_cost")}
        self._save()

    def record_trade(self, code, side, shares, price, amount):
        """記錄一筆（手動確認的）買賣並更新庫存。賣超過持股會拋出 ValueError。"""
        h = self.holdings.get(code, {"shares": 0, "avg_cost": None})
        if side == "buy":
            cost = h.get("avg_cost") or price
            total = h["shares"] * cost + shares * price
            new_shares = h["shares"] + shares
            self.holdings[code] = {"shares": new_shares, "avg_cost": round(total / new_shares, 4)}
        else:
            if shares > h["shares"]:
                raise ValueError(f"持股只有 {h['shares']} 股，無法賣出 {shares} 股")
            left = h["shares"] - shares
            if left == 0:
                self.holdings.pop(code, None)
            else:
                self.holdings[code] = {"shares": left, "avg_cost": h.get("avg_cost")}
        self.trades.append({"time": datetime.now().isoformat(timespec="seconds"), "code": code,
                            "side": side, "shares": shares, "price": price, "amount": amount})
        self._save()

    # ---- 買賣規劃（只是清單，不會下單）
    def _save_plans(self):
        self.plan_file.write_text(json.dumps(self.plans, ensure_ascii=False, indent=1), encoding="utf-8")

    def add_plan(self, code, side, shares):
        self.plans.append({"code": code, "side": side, "shares": int(shares)})
        self._save_plans()

    def remove_plans(self, indexes):
        for i in sorted(set(indexes), reverse=True):
            if 0 <= i < len(self.plans):
                del self.plans[i]
        self._save_plans()

    def clear_plans(self):
        self.plans = []
        self._save_plans()

    def check_plans(self):
        """檢查規劃是否會賣超過持股，回傳錯誤訊息或 None。"""
        left = {c: h["shares"] for c, h in self.holdings.items()}
        for p in self.plans:
            d = p["shares"] if p["side"] == "buy" else -p["shares"]
            left[p["code"]] = left.get(p["code"], 0) + d
            if left[p["code"]] < 0:
                return f"{p['code']} 規劃賣出超過持股"
        return None

    # ---- 關注清單 / 備註 / 實際領到的紀念品
    def get_meta(self, code):
        return self.meta.get(code, {"watch": False, "note": "", "received": {}})

    def update_meta(self, code, _save=True, **kw):
        m = dict(self.get_meta(code))
        m["received"] = dict(m.get("received", {}))
        if "received_year" in kw:
            y, txt = kw.pop("received_year")
            if txt:
                m["received"][str(y)] = txt
            else:
                m["received"].pop(str(y), None)
        m.update(kw)
        if m["watch"] or m["note"] or m["received"]:
            self.meta[code] = m
        else:
            self.meta.pop(code, None)
        if _save:
            self.save_meta()

    def save_meta(self):
        self.meta_file.write_text(json.dumps(self.meta, ensure_ascii=False, indent=1), encoding="utf-8")

    def set_watch_many(self, codes, watch):
        for c in codes:
            self.update_meta(c, _save=False, watch=watch)
        self.save_meta()

    def add_plans(self, codes, side, shares):
        for c in codes:
            self.plans.append({"code": c, "side": side, "shares": int(shares)})
        self._save_plans()
