@echo off
REM 在 Windows 上打包 -> dist\股東會紀念品.exe（需先安裝 Python 3.12+，含 tkinter）
cd /d %~dp0
if not exist .venv python -m venv .venv
.venv\Scripts\python -m pip install pillow pyinstaller
.venv\Scripts\python tools\make_icon.py
.venv\Scripts\pyinstaller --noconfirm --clean --windowed --onefile --name "股東會紀念品" ^
  --icon assets\icon.ico --add-data "assets\icon.png;assets" app_main.py
echo 完成：dist\股東會紀念品.exe（資料存於 %%APPDATA%%\ShareholderSouvenirs）
