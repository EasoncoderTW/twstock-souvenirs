"""Tkinter GUI：股票 / 買賣規劃 / 提醒 三個分頁。"""
import os
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import date
from pathlib import Path
from tkinter import messagebox, ttk

from . import data_source, trading
from .storage import Store

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))  # 資源（icon）位置


def data_root():
    """打包後的執行檔把資料存到使用者目錄；開發時存在專案內。"""
    if not getattr(sys, "frozen", False):
        return ROOT
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path.home() / ".local" / "share"
    return base / "ShareholderSouvenirs"
FILTERS = ["全部", "已持有", "未持有", "關注中", "已在規劃中", "最後買進日未過"]
APP_DEFAULTS = {**trading.DEFAULT_SETTINGS, "reminder_days": 14}
SETTING_FIELDS = [
    ("fee_rate", "手續費率", "法定 0.001425"),
    ("fee_discount", "手續費折數", "2.8 折請填 0.28；無折扣填 1"),
    ("min_fee", "整股最低手續費(元)", "多數券商 20"),
    ("odd_min_fee", "零股最低手續費(元)", "不足 1000 股，多數 1"),
    ("tax_rate", "賣出證交稅率", "股票 0.003；ETF 0.001"),
    ("reminder_days", "提醒天數", "最後買進日/開會日幾天內列入提醒"),
]
PALETTES = {  # 低飽和度避免刺眼
    "light": {"held": "#e3f1e3", "watch": "#faf0cf", "zebra": "#f6f6f6", "planned": "#d6e6fa", "fg": "#1d1d1f",
              "bg": "#ececec", "field": "#ffffff", "btn": "#dcdcdc", "sel": "#b8d0ee"},
    "dark": {"held": "#24402d", "watch": "#4a4223", "zebra": "#2a2a2c", "planned": "#2b4468", "fg": "#e8e8e8",
             "bg": "#2b2b2d", "field": "#1e1e20", "btn": "#444447", "sel": "#3d5a80"},
}
THEMES = [("auto", "跟隨系統"), ("light", "淺色"), ("dark", "深色")]
IS_MAC = sys.platform == "darwin"


def fmt_money(x):
    return f"{x:,.0f}"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("股東會紀念品整理")
        self.geometry("1320x820")
        self.minsize(1000, 640)
        self.store = Store(data_root() / "data")
        self.cache_dir = data_root() / "data" / "cache"
        self.stocks, self.years = {}, []
        self.sort_col, self.sort_rev = "last_buy", True
        self.iconify_app()
        self.trees, self.texts = [], []
        self.theme = self.store.settings.get("theme", "auto")
        self.apply_theme()
        self.selected = None
        self._build()
        self.refresh(force=False)

    # ---------------------------------------------------------------- theme
    def apply_theme(self):
        """mac 用系統 appearance 切換；其他平台改用 clam 主題自行上色。"""
        if IS_MAC:
            mode = {"auto": "auto", "light": "aqua", "dark": "darkaqua"}[self.theme]
            self.attributes("-appearance", mode)
            self.update_idletasks()
            dark = bool(self.attributes("-isdark")) if self.theme == "auto" else self.theme == "dark"
        else:
            dark = self.theme == "dark"
        self.pal = PALETTES["dark" if dark else "light"]
        if not IS_MAC:
            p, st = self.pal, ttk.Style(self)
            st.theme_use("clam")
            self.configure(background=p["bg"])
            st.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["field"],
                         bordercolor=p["btn"], lightcolor=p["btn"], darkcolor=p["btn"])
            st.configure("TButton", background=p["btn"], foreground=p["fg"])
            st.map("TButton", background=[("active", p["sel"])])
            st.configure("TNotebook.Tab", background=p["btn"], foreground=p["fg"], padding=(10, 4))
            st.map("TNotebook.Tab", background=[("selected", p["bg"])])
            st.configure("Treeview", background=p["field"], fieldbackground=p["field"], foreground=p["fg"])
            st.configure("Treeview.Heading", background=p["btn"], foreground=p["fg"])
            st.map("Treeview", background=[("selected", p["sel"])], foreground=[("selected", p["fg"])])
            st.configure("TCombobox", fieldbackground=p["field"], foreground=p["fg"], background=p["btn"])
            self.option_add("*TCombobox*Listbox.background", p["field"])
            self.option_add("*TCombobox*Listbox.foreground", p["fg"])
        ttk.Style(self).configure("Treeview", rowheight=24)
        for tree in self.trees:
            self.style_tree(tree)
        for tx in self.texts:
            self.style_text(tx)

    def style_tree(self, tree):
        for tag in ("planned", "held", "watch", "zebra"):
            tree.tag_configure(tag, background=self.pal[tag], foreground=self.pal["fg"])

    def style_text(self, tx):
        if not IS_MAC:
            tx.configure(background=self.pal["field"], foreground=self.pal["fg"], insertbackground=self.pal["fg"])

    def iconify_app(self):
        f = ROOT / "assets" / "icon.png"
        if f.exists():
            try:
                self._icon = tk.PhotoImage(file=str(f))
                self.iconphoto(True, self._icon)
            except tk.TclError:
                pass

    # ================================================================ build
    def _build(self):
        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        ttk.Button(top, text="重新抓取資料", command=lambda: self.refresh(force=True)).pack(side="left")
        ttk.Button(top, text="⚙ 設定", command=self.open_settings).pack(side="left", padx=6)
        self.status = tk.StringVar(value="")
        ttk.Label(top, textvariable=self.status, foreground="#666").pack(side="left", padx=8)
        ttk.Label(top, text="真實下單已停用（僅試算 / 記錄本地庫存）", foreground="#b00").pack(side="right")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.tab_stocks = ttk.Frame(self.nb)
        self.tab_plan = ttk.Frame(self.nb)
        self.tab_remind = ttk.Frame(self.nb)
        self.nb.add(self.tab_stocks, text="股票")
        self.nb.add(self.tab_plan, text="買賣規劃")
        self.nb.add(self.tab_remind, text="提醒")
        self._build_stocks()
        self._build_plan()
        self._build_remind()

    def _tree(self, parent, cols, **kw):
        f = ttk.Frame(parent)
        tree = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings", **kw)
        for key, text, w, *anc in cols:
            tree.heading(key, text=text)
            tree.column(key, width=w, anchor=anc[0] if anc else "w")
        sb = ttk.Scrollbar(f, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.trees.append(tree)
        self.style_tree(tree)
        return f, tree

    # ---------------------------------------------------------------- stocks tab
    def _build_stocks(self):
        bar = ttk.Frame(self.tab_stocks, padding=(0, 8))
        bar.pack(fill="x")
        ttk.Label(bar, text="篩選").pack(side="left")
        self.filter_var = tk.StringVar(value="全部")
        cb = ttk.Combobox(bar, values=FILTERS, textvariable=self.filter_var, width=14, state="readonly")
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.populate())
        ttk.Label(bar, text="搜尋").pack(side="left", padx=(12, 0))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.populate())
        ttk.Entry(bar, textvariable=self.search_var, width=24).pack(side="left", padx=4)
        ttk.Label(bar, text="（代號 / 名稱 / 紀念品 / 備註）", foreground="#888").pack(side="left")

        bulk = ttk.Frame(self.tab_stocks)
        bulk.pack(fill="x", pady=(0, 6))
        self.sel_var = tk.StringVar(value="已選 0 檔")
        ttk.Label(bulk, textvariable=self.sel_var, width=10).pack(side="left")
        ttk.Button(bulk, text="全選目前清單", command=self.select_all).pack(side="left")
        ttk.Button(bulk, text="★ 加入關注", command=lambda: self.bulk_watch(True)).pack(side="left", padx=(12, 0))
        ttk.Button(bulk, text="☆ 取消關注", command=lambda: self.bulk_watch(False)).pack(side="left", padx=4)
        ttk.Button(bulk, text="＋ 加入買賣規劃（用右側動作與股數）", command=self.add_plan).pack(side="left", padx=(12, 0))
        ttk.Label(bulk, text="多選：Shift 連選、⌘/Ctrl 點選、⌘/Ctrl+A 全選", foreground="#888").pack(side="right")

        paned = ttk.PanedWindow(self.tab_stocks, orient="horizontal")
        paned.pack(fill="both", expand=True)
        self.cols = [("watch", "★", 30, "center"), ("code", "代號", 60), ("name", "名稱", 90),
                     ("close", "股價", 70, "e"), ("shares", "持股", 70, "e"), ("plan", "規劃", 100), ("souvenir", "今年紀念品", 190),
                     ("last_buy", "最後買進", 90), ("meeting", "開會日", 90), ("prev", "去年紀念品", 160)]
        lf, self.tree = self._tree(paned, self.cols, selectmode="extended")
        for key, text, *_ in self.cols:
            self.tree.heading(key, command=lambda k=key: self.sort_by(k))
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        for k in ("<Command-a>", "<Control-a>"):
            self.tree.bind(k, lambda e: (self.select_all(), "break")[1])
        paned.add(lf, weight=3)

        right = ttk.Frame(paned, padding=(10, 0, 0, 0))
        paned.add(right, weight=2)
        self.after(300, lambda: paned.sashpos(0, max(520, self.winfo_width() - 500)))

        head = ttk.Frame(right)
        head.pack(fill="x")
        self.title_var = tk.StringVar(value="請從左側選擇股票")
        ttk.Label(head, textvariable=self.title_var, font=("", 15, "bold")).pack(side="left")
        ttk.Button(head, text="玩股網 ↗", command=self.open_web).pack(side="right")
        self.watch_var = tk.BooleanVar()
        ttk.Checkbutton(head, text="★ 關注", variable=self.watch_var, command=self.toggle_watch).pack(side="right", padx=8)
        self.info_var = tk.StringVar()
        ttk.Label(right, textvariable=self.info_var, justify="left").pack(anchor="w", pady=(2, 6))

        ttk.Label(right, text="歷年紀念品（含實際領到）").pack(anchor="w")
        self.hist = tk.Text(right, height=8, wrap="word", state="disabled")
        self.hist.pack(fill="x")
        self.texts.append(self.hist)
        self.style_text(self.hist)

        nf = ttk.LabelFrame(right, text="備註 / 實際領到的紀念品", padding=6)
        nf.pack(fill="x", pady=6)
        self.note = tk.Text(nf, height=2, wrap="word")
        self.note.grid(row=0, column=0, columnspan=4, sticky="ew")
        self.texts.append(self.note)
        self.style_text(self.note)
        ttk.Button(nf, text="儲存備註", command=self.save_note).grid(row=0, column=4, padx=(6, 0), sticky="ns")
        self.rec_year = tk.StringVar()
        self.rec_year_cb = ttk.Combobox(nf, textvariable=self.rec_year, width=6, state="readonly")
        self.rec_year_cb.grid(row=1, column=0, pady=(6, 0))
        self.rec_text = tk.StringVar()
        ttk.Entry(nf, textvariable=self.rec_text).grid(row=1, column=1, columnspan=3, sticky="ew", pady=(6, 0), padx=4)
        ttk.Button(nf, text="記錄實際領到", command=self.save_received).grid(row=1, column=4, padx=(6, 0), pady=(6, 0))
        nf.columnconfigure(3, weight=1)

        inv = ttk.LabelFrame(right, text="手動輸入庫存", padding=6)
        inv.pack(fill="x")
        self.inv_shares, self.inv_cost = tk.StringVar(), tk.StringVar()
        ttk.Label(inv, text="持股").pack(side="left")
        ttk.Entry(inv, textvariable=self.inv_shares, width=9).pack(side="left", padx=4)
        ttk.Label(inv, text="均價(選填)").pack(side="left")
        ttk.Entry(inv, textvariable=self.inv_cost, width=9).pack(side="left", padx=4)
        ttk.Button(inv, text="儲存庫存", command=self.save_holding).pack(side="left", padx=4)

        tr = ttk.LabelFrame(right, text="買進 / 賣出試算", padding=6)
        tr.pack(fill="x", pady=6)
        self.side = tk.StringVar(value="buy")
        ttk.Radiobutton(tr, text="買進", variable=self.side, value="buy", command=self.update_estimate).grid(row=0, column=0)
        ttk.Radiobutton(tr, text="賣出", variable=self.side, value="sell", command=self.update_estimate).grid(row=0, column=1)
        ttk.Label(tr, text="股數").grid(row=0, column=2, padx=(12, 0))
        self.qty = tk.StringVar(value="1")
        self.qty.trace_add("write", lambda *a: self.update_estimate())
        ttk.Entry(tr, textvariable=self.qty, width=9).grid(row=0, column=3, padx=4)
        self.est_var = tk.StringVar()
        ttk.Label(tr, textvariable=self.est_var, justify="left", font=("", 12)).grid(row=1, column=0, columnspan=6, sticky="w", pady=6)
        ttk.Button(tr, text="加入買賣規劃", command=self.add_plan).grid(row=2, column=0, columnspan=3, sticky="ew", padx=(0, 3))
        ttk.Button(tr, text="已手動成交 → 記錄", command=self.record_trade).grid(row=2, column=3, columnspan=3, sticky="ew")
        tr.columnconfigure((4, 5), weight=1)

    # ---------------------------------------------------------------- plan tab
    def _build_plan(self):
        ttk.Label(self.tab_plan, padding=(0, 8), foreground="#666",
                  text="先在「股票」分頁把想買 / 想賣的加入這裡，確認總金額後再一次記錄成交（只更新本地庫存，不會下單）。").pack(anchor="w")
        cols = [("code", "代號", 70), ("name", "名稱", 110), ("side", "動作", 60), ("shares", "股數", 80, "e"),
                ("price", "股價", 80, "e"), ("gross", "成交金額", 100, "e"), ("fee", "手續費", 70, "e"),
                ("tax", "證交稅", 70, "e"), ("net", "預估扣款(+) / 返還(−)", 160, "e")]
        f, self.plan_tree = self._tree(self.tab_plan, cols, selectmode="extended")
        f.pack(fill="both", expand=True)
        self.plan_sum = tk.StringVar()
        ttk.Label(self.tab_plan, textvariable=self.plan_sum, font=("", 13, "bold"), padding=(0, 8)).pack(anchor="w")
        bf = ttk.Frame(self.tab_plan)
        bf.pack(fill="x", pady=(0, 6))
        ttk.Button(bf, text="移除選取", command=self.remove_plan).pack(side="left")
        ttk.Button(bf, text="清空", command=self.clear_plan).pack(side="left", padx=6)
        ttk.Button(bf, text="全部已手動成交 → 記錄並更新庫存", command=self.execute_plan).pack(side="right")

    def refresh_plan(self):
        self.plan_tree.delete(*self.plan_tree.get_children())
        buy = sell = 0
        for i, p in enumerate(self.store.plans):
            s = self.stocks.get(p["code"])
            if not s or not s.get("close"):
                continue
            e = trading.estimate(p["side"], p["shares"], s["close"], self.store.settings)
            if p["side"] == "buy":
                buy += e.net
            else:
                sell += e.net
            self.plan_tree.insert("", "end", iid=str(i), values=(
                p["code"], s["name"], "買進" if p["side"] == "buy" else "賣出", p["shares"], f"{s['close']:g}",
                fmt_money(e.gross), e.fee, e.tax or "", fmt_money(e.net if p["side"] == "buy" else -e.net)),
                tags=("held",) if p["side"] == "sell" else ())
        net = buy - sell
        self.plan_sum.set(f"買進扣款 {fmt_money(buy)}　賣出返還 {fmt_money(sell)}　→ "
                          + (f"需準備 {fmt_money(net)} 元" if net >= 0 else f"淨返還 {fmt_money(-net)} 元"))
        n = len(self.store.plans)
        self.nb.tab(self.tab_plan, text=f"買賣規劃 ({n})" if n else "買賣規劃")

    def remove_plan(self):
        self.store.remove_plans([int(i) for i in self.plan_tree.selection()])
        self.refresh_plan()
        self.populate()

    def clear_plan(self):
        if self.store.plans and messagebox.askyesno("確認", "清空全部規劃？"):
            self.store.clear_plans()
            self.refresh_plan()
            self.populate()

    def execute_plan(self):
        if not self.store.plans:
            return
        err = self.store.check_plans()
        if err:
            messagebox.showerror("無法執行", err)
            return
        if not messagebox.askyesno("確認", f"{self.plan_sum.get()}\n\n這只會把 {len(self.store.plans)} 筆規劃"
                                           "記錄到本地庫存，不會送出任何委託。確定？"):
            return
        for p in list(self.store.plans):
            s = self.stocks.get(p["code"])
            if not s or not s.get("close"):
                messagebox.showerror("錯誤", f"{p['code']} 無股價，已中止")
                break
            e = trading.estimate(p["side"], p["shares"], s["close"], self.store.settings)
            self.store.record_trade(p["code"], p["side"], p["shares"], s["close"], round(e.net))
            self.store.remove_plans([0])
        self.populate()
        self.refresh_plan()
        self.on_select()

    # ---------------------------------------------------------------- remind tab
    def _build_remind(self):
        self.remind_hint = tk.StringVar()
        ttk.Label(self.tab_remind, textvariable=self.remind_hint, padding=(0, 8), foreground="#666").pack(anchor="w")
        cols = [("kind", "類型", 150), ("code", "代號", 60), ("name", "名稱", 100), ("souvenir", "紀念品", 240),
                ("date", "日期", 90), ("left", "倒數", 90), ("held", "持股", 70, "e")]
        f, self.remind_tree = self._tree(self.tab_remind, cols, selectmode="browse")
        f.pack(fill="both", expand=True)
        self.remind_tree.bind("<Double-1>", self.remind_open)

    def refresh_remind(self):
        days = int(self.store.settings.get("reminder_days", APP_DEFAULTS["reminder_days"]))
        today, cur = date.today(), (self.years[-1] if self.years else date.today().year)
        items = []
        for code, s in self.stocks.items():
            held = self.store.shares(code)
            watch = self.store.get_meta(code).get("watch")
            if not (held or watch):
                continue
            h = s["history"].get(cur)
            if not h:
                continue
            lb, md = date.fromisoformat(h["last_buy"]), date.fromisoformat(h["meeting"])
            if not held and 0 <= (lb - today).days <= days:
                items.append(((lb - today).days, "買進截止（關注未持有）", s, h["last_buy"], f"{(lb - today).days} 天"))
            if held and 0 <= (md - today).days <= days:
                items.append(((md - today).days, "即將開會（已持有）", s, h["meeting"], f"{(md - today).days} 天"))
            got = self.store.get_meta(code).get("received", {}).get(str(cur))
            if held and 0 < (today - md).days <= 90 and not got:
                items.append((999 + (today - md).days, "已開會，請記錄領取", s, h["meeting"], f"過 {(today - md).days} 天"))
        items.sort(key=lambda x: x[0])
        self.remind_tree.delete(*self.remind_tree.get_children())
        for _, kind, s, d, left in items:
            self.remind_tree.insert("", "end", iid=f"{s['code']}|{kind}", values=(
                kind, s["code"], s["name"], s["history"][cur]["souvenir"], d, left, self.store.shares(s["code"]) or ""))
        self.remind_hint.set(f"持有或關注的股票，{days} 天內的重要日期（可在「設定」調整）。雙擊可跳到該股票。" if items
                             else f"目前沒有 {days} 天內需要處理的項目。把想追的股票勾「★ 關注」就會出現在這裡。")
        n = len(items)
        self.nb.tab(self.tab_remind, text=f"提醒 ({n})" if n else "提醒")

    def remind_open(self, _e=None):
        sel = self.remind_tree.selection()
        if sel:
            self.nb.select(self.tab_stocks)
            self.search_var.set("")
            self.filter_var.set("全部")
            self.populate()
            code = sel[0].split("|")[0]
            if self.tree.exists(code):
                self.tree.selection_set(code)
                self.tree.see(code)

    # ================================================================ data
    def refresh(self, force):
        self.status.set("載入中…")

        def work():
            try:
                stocks, years = data_source.load_all(self.cache_dir, force=force,
                                                     log=lambda s: self.after(0, self.status.set, s))
                self.after(0, self.loaded, stocks, years, None)
            except Exception as e:
                self.after(0, self.loaded, None, None, e)
        threading.Thread(target=work, daemon=True).start()

    def loaded(self, stocks, years, err):
        if err:
            self.status.set("載入失敗")
            messagebox.showerror("載入失敗", f"無法取得資料：{err}")
            return
        self.stocks, self.years = stocks, years
        self.status.set(f"共 {len(stocks)} 檔　資料年度 {years[0]}–{years[-1]}")
        self.rec_year_cb.config(values=[str(y) for y in reversed(years)])
        self.rec_year.set(str(years[-1]))
        self.populate()
        self.refresh_plan()
        self.refresh_remind()

    def _row(self, s):
        cur = self.years[-1]
        h_cur, h_prev = s["history"].get(cur), s["history"].get(cur - 1)
        close = s.get("close")
        return {
            "watch": "★" if self.store.get_meta(s["code"]).get("watch") else "",
            "code": s["code"], "name": s["name"], "close": f"{close:g}" if close else "-",
            "shares": self.store.shares(s["code"]) or "",
            "plan": self.plan_text(s["code"]),
            "souvenir": h_cur["souvenir"] if h_cur else "(今年無資料)",
            "last_buy": h_cur["last_buy"] if h_cur else "",
            "meeting": h_cur["meeting"] if h_cur else "",
            "prev": h_prev["souvenir"] if h_prev else "",
        }

    def plan_text(self, code):
        buy = sum(p["shares"] for p in self.store.plans if p["code"] == code and p["side"] == "buy")
        sell = sum(p["shares"] for p in self.store.plans if p["code"] == code and p["side"] == "sell")
        return " / ".join(x for x in (f"買 {buy:,}" if buy else "", f"賣 {sell:,}" if sell else "") if x)

    def populate(self):
        keep = [c for c in self.tree.selection()]
        today = date.today().isoformat()
        mode, q = self.filter_var.get(), self.search_var.get().strip().lower()
        rows = []
        for s in self.stocks.values():
            r = self._row(s)
            meta = self.store.get_meta(s["code"])
            held = bool(self.store.shares(s["code"]))
            if mode == "已持有" and not held:
                continue
            if mode == "未持有" and held:
                continue
            if mode == "關注中" and not meta.get("watch"):
                continue
            if mode == "已在規劃中" and not r["plan"]:
                continue
            if mode == "最後買進日未過" and not (r["last_buy"] and r["last_buy"] >= today):
                continue
            if q and q not in f"{r['code']} {r['name']} {r['souvenir']} {r['prev']} {meta.get('note', '')}".lower():
                continue
            rows.append((r, held, bool(meta.get("watch"))))

        def key(item):
            v = item[0][self.sort_col]
            if self.sort_col in ("close", "shares"):
                try:
                    return (0, float(v))
                except (TypeError, ValueError):
                    return (1, 0)
            return (v == "", v)
        rows.sort(key=key, reverse=self.sort_rev)
        self.tree.delete(*self.tree.get_children())
        for i, (r, held, watch) in enumerate(rows):
            tag = "planned" if r["plan"] else "held" if held else "watch" if watch else "zebra" if i % 2 else ""
            self.tree.insert("", "end", iid=r["code"], values=[r[c[0]] for c in self.cols], tags=(tag,) if tag else ())
        keep = [c for c in keep if self.tree.exists(c)]
        if keep:
            self.tree.selection_set(keep)
        self.status.set(f"共 {len(self.stocks)} 檔　顯示 {len(rows)} 檔　　底色：藍＝已在規劃　綠＝持有　黃＝關注")

    def sort_by(self, col):
        self.sort_rev = (not self.sort_rev) if col == self.sort_col else False
        self.sort_col = col
        self.populate()

    # ================================================================ detail
    def on_select(self, _e=None):
        sel = self.tree.selection()
        self.sel_var.set(f"已選 {len(sel)} 檔")
        if len(sel) > 1:
            self.selected = None
            names = "、".join(self.stocks[c]["name"] for c in sel[:6]) + ("…" if len(sel) > 6 else "")
            self.title_var.set(f"已選取 {len(sel)} 檔")
            self.info_var.set(names + "\n可用上方按鈕批次關注 / 加入規劃（單檔詳細資料請只選一檔）")
            self.update_estimate()
            return
        if sel:
            self.selected = sel[0]
        if not self.selected or self.selected not in self.stocks:
            return
        code = self.selected
        s, meta = self.stocks[code], self.store.get_meta(code)
        self.title_var.set(f"{code} {s['name']}")
        close, prev = s.get("close"), s.get("prev")
        chg = f"（{close - prev:+g}）" if close and prev else ""
        h = self.store.holdings.get(code, {})
        self.info_var.set(f"股價 {close if close else '-'} {chg}　持股 {h.get('shares', 0)} 股"
                          + (f"　均價 {h['avg_cost']}" if h.get("avg_cost") else ""))
        self.inv_shares.set(str(h.get("shares", 0)))
        self.inv_cost.set(str(h["avg_cost"]) if h.get("avg_cost") else "")
        self.watch_var.set(bool(meta.get("watch")))
        self.note.delete("1.0", "end")
        self.note.insert("1.0", meta.get("note", ""))
        lines = []
        for y in sorted(s["history"], reverse=True):
            r = s["history"][y]
            got = meta.get("received", {}).get(str(y))
            lines.append(f"【{y}】{r['souvenir']}" + (f"　✔ 實領：{got}" if got else "")
                         + f"\n    開會 {r['meeting']}（{r['type'] or ''}）最後買進 {r['last_buy']}"
                         + ("　零股寄單" if r["odd_notice"] else ""))
        self.hist.config(state="normal")
        self.hist.delete("1.0", "end")
        self.hist.insert("1.0", "\n".join(lines) or "無資料")
        self.hist.config(state="disabled")
        self.rec_text.set(meta.get("received", {}).get(self.rec_year.get(), ""))
        self.update_estimate()

    def open_web(self):
        if self.selected:
            webbrowser.open(f"https://www.wantgoo.com/stock/{self.selected}")

    def toggle_watch(self):
        codes = self.tree.selection() or ((self.selected,) if self.selected else ())
        if codes:
            self.store.set_watch_many(codes, self.watch_var.get())
            self.populate()
            self.refresh_remind()

    def select_all(self):
        self.tree.selection_set(self.tree.get_children())

    def bulk_watch(self, watch):
        codes = self.tree.selection()
        if not codes:
            messagebox.showinfo("提示", "請先在左側選取股票")
            return
        self.store.set_watch_many(codes, watch)
        self.populate()
        self.on_select()
        self.refresh_remind()
        self.status.set(f"已{'加入' if watch else '取消'}關注 {len(codes)} 檔")

    def save_note(self):
        if self.selected and len(self.tree.selection()) <= 1:
            self.store.update_meta(self.selected, note=self.note.get("1.0", "end").strip())
            self.populate()

    def save_received(self):
        if self.selected and len(self.tree.selection()) <= 1:
            self.store.update_meta(self.selected, received_year=(self.rec_year.get(), self.rec_text.get().strip()))
            self.on_select()
            self.refresh_remind()

    def _qty(self):
        try:
            v = int(self.qty.get())
            return v if v > 0 else None
        except ValueError:
            return None

    def update_estimate(self):
        sel = self.tree.selection()
        n = self._qty()
        if len(sel) > 1:
            if n is None:
                self.est_var.set("請輸入有效股數（正整數）")
                return
            tot, miss = 0, 0
            for c in sel:
                px = self.stocks[c].get("close")
                if not px:
                    miss += 1
                    continue
                tot += trading.estimate(self.side.get(), n, px, self.store.settings).net
            lab = "預估扣款合計" if self.side.get() == "buy" else "預估返還合計"
            self.est_var.set(f"{len(sel)} 檔 × 各 {n} 股\n{lab}：{fmt_money(tot)} 元" + (f"\n（{miss} 檔無股價未計）" if miss else ""))
            return
        if not self.selected:
            return
        s = self.stocks[self.selected]
        if not s.get("close") or n is None:
            self.est_var.set("請輸入有效股數（正整數），且需有股價")
            return
        e = trading.estimate(self.side.get(), n, s["close"], self.store.settings)
        extra = f"\n手續費 {e.fee}" + (f"　證交稅 {e.tax}" if e.side == "sell" else "")
        warn = "\n⚠ 超過目前持股" if e.side == "sell" and n > self.store.shares(s["code"]) else ""
        self.est_var.set(f"成交金額 {fmt_money(e.gross)}{extra}\n{e.label}：{fmt_money(e.net)} 元{warn}")

    # ================================================================ actions
    def save_holding(self):
        if not self.selected or len(self.tree.selection()) > 1:
            return
        try:
            n = int(self.inv_shares.get())
            assert n >= 0
        except (ValueError, AssertionError):
            messagebox.showerror("錯誤", "持股必須是非負整數")
            return
        cost = None
        if self.inv_cost.get().strip():
            try:
                cost = float(self.inv_cost.get())
            except ValueError:
                messagebox.showerror("錯誤", "均價格式不正確")
                return
        self.store.set_holding(self.selected, n, cost)
        self.populate()
        self.on_select()
        self.refresh_remind()

    def add_plan(self):
        n = self._qty()
        codes = list(self.tree.selection()) or ([self.selected] if self.selected else [])
        if not codes or n is None:
            messagebox.showerror("錯誤", "請選擇股票並輸入有效股數")
            return
        codes = [c for c in codes if self.stocks.get(c, {}).get("close")]
        dup = [c for c in codes if any(p["code"] == c and p["side"] == self.side.get() for p in self.store.plans)]
        if dup:
            names = "、".join(f"{c} {self.stocks[c]['name']}" for c in dup[:8]) + ("…" if len(dup) > 8 else "")
            ans = messagebox.askyesnocancel("重複加入？", f"其中 {len(dup)} 檔已有相同動作的規劃：\n{names}\n\n"
                                            "是 = 略過這些，只加入其餘\n否 = 仍全部加入（會重複）\n取消 = 不加入")
            if ans is None:
                return
            if ans:
                codes = [c for c in codes if c not in dup]
        if not codes:
            self.status.set("沒有新增任何規劃（都已在規劃中）")
            return
        self.store.add_plans(codes, self.side.get(), n)
        self.refresh_plan()
        self.populate()
        self.status.set(f"已加入規劃 {len(codes)} 檔（共 {len(self.store.plans)} 筆）　請至「買賣規劃」分頁查看總金額")

    def record_trade(self):
        if len(self.tree.selection()) > 1:
            messagebox.showinfo("提示", "多選時請改用「加入買賣規劃」，再到規劃分頁統一記錄")
            return
        s, n = self.stocks.get(self.selected), self._qty()
        if not s or n is None or not s.get("close"):
            messagebox.showerror("錯誤", "請輸入有效股數且需有股價")
            return
        e = trading.estimate(self.side.get(), n, s["close"], self.store.settings)
        side_txt = "買進" if e.side == "buy" else "賣出"
        if not messagebox.askyesno("確認", f"這只會更新本地庫存，不會送出任何委託。\n\n{side_txt} {s['name']} {n} 股 @ {s['close']}\n"
                                          f"{e.label} {fmt_money(e.net)} 元\n\n確定記錄？"):
            return
        try:
            self.store.record_trade(s["code"], e.side, n, s["close"], round(e.net))
        except ValueError as ex:
            messagebox.showerror("錯誤", str(ex))
            return
        self.populate()
        self.on_select()
        self.refresh_remind()

    def open_settings(self):
        win = tk.Toplevel(self)
        win.title("設定")
        win.transient(self)
        cur = {**APP_DEFAULTS, "theme": "auto", **self.store.settings}
        vars_ = {}
        for i, (k, label, hint) in enumerate(SETTING_FIELDS):
            ttk.Label(win, text=label).grid(row=i, column=0, sticky="e", padx=8, pady=4)
            vars_[k] = tk.StringVar(value=str(cur[k]))
            ttk.Entry(win, textvariable=vars_[k], width=12).grid(row=i, column=1, pady=4)
            ttk.Label(win, text=hint, foreground="#777").grid(row=i, column=2, sticky="w", padx=8)

        def save():
            new = {}
            for k, label, _ in SETTING_FIELDS:
                try:
                    x = float(vars_[k].get())
                    if x < 0:
                        raise ValueError
                except ValueError:
                    messagebox.showerror("錯誤", f"「{label}」必須是非負數字", parent=win)
                    return
                new[k] = x
            new["theme"] = {n: k for k, n in THEMES}[theme_var.get()]
            self.store.save_settings(new)
            if new["theme"] != self.theme:
                self.theme = new["theme"]
                self.apply_theme()
            win.destroy()
            self.update_estimate()
            self.refresh_plan()
            self.refresh_remind()

        def reset():
            for k, v in vars_.items():
                v.set(str(APP_DEFAULTS[k]))
            theme_var.set("跟隨系統")
        r = len(SETTING_FIELDS)
        ttk.Label(win, text="外觀").grid(row=r, column=0, sticky="e", padx=8, pady=4)
        theme_var = tk.StringVar(value=dict(THEMES)[cur.get("theme", "auto")])
        ttk.Combobox(win, textvariable=theme_var, values=[n for _, n in THEMES], state="readonly",
                     width=10).grid(row=r, column=1, pady=4)
        ttk.Label(win, text="亮 / 暗模式", foreground="#777").grid(row=r, column=2, sticky="w", padx=8)
        bf = ttk.Frame(win)
        bf.grid(row=r + 1, column=0, columnspan=3, pady=8)
        ttk.Button(bf, text="還原預設", command=reset).pack(side="left", padx=4)
        ttk.Button(bf, text="儲存", command=save).pack(side="left", padx=4)
