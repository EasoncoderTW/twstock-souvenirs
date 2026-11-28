# 股東會紀念品整理 (MVP)

```bash
uv venv --python 3.12 .venv   # 一次性：自帶 Tk 9.0（系統 Tk 8.5 在深色模式會整片黑）
.venv/bin/python main.py       # 只用標準庫 + tkinter，無需安裝套件
```

- 資料來源：玩股網 JSON（紀念品 / 股價 / 假日），快取於 `data/cache/`
- 庫存與交易紀錄：`data/holdings.json`、`data/trades.json`（手動輸入）
- 買賣試算：手續費率、折數、最低手續費、證交稅率可在 GUI「⚙ 設定」調整（存 `data/settings.json`）；「記錄成交」只更新本地庫存
- 真實下單：`souvenir_app/trading.py` 內 `BrokerAPI` 僅為預留介面，`LIVE_TRADING_ENABLED=False`，呼叫一律拋例外

## 分頁
- **股票**：清單 / 篩選（含「關注中」）/ 詳細、★ 關注、備註、實際領到的紀念品、庫存、試算
- **買賣規劃**：暫存想買想賣的清單，顯示總扣款 / 返還；確認後一次記錄到本地庫存
- **提醒**：持有或關注的股票，N 天內的買進截止 / 開會日，以及已開會但尚未記錄領取者

資料檔（`data/`）：`holdings.json` `trades.json` `plans.json` `meta.json` `settings.json`

## 打包成執行檔
- macOS：`./build_macos.sh` → `dist/股東會紀念品.app`
- Windows：在 Windows 機器執行 `build_windows.bat` → `dist\股東會紀念品.exe`（PyInstaller 無法在 Mac 上交叉打包 Windows）
- 沒有 Windows 機器：把專案放上 GitHub，手動執行 `.github/workflows/build.yml`（同時產出兩平台）
- 打包版的資料存在使用者目錄（mac：`~/Library/Application Support/ShareholderSouvenirs`；Windows：`%APPDATA%\ShareholderSouvenirs`），與開發版的 `data/` 分開
- Logo：`python tools/make_icon.py` 產生 `assets/icon.png`、`icon.ico`

## 備註
- 資料來源為玩股網公開頁面的 JSON，僅供個人使用，請勿大量或高頻抓取。
- 本工具不提供投資建議；金額試算僅供參考，實際以券商成交為準。
