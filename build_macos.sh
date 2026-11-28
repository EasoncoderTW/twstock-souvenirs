#!/bin/bash
# 在 macOS 上打包 → dist/股東會紀念品.app
set -e
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "需要 uv：https://docs.astral.sh/uv/"; exit 1; }
[ -d .venv ] || uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python pillow pyinstaller
.venv/bin/python tools/make_icon.py

# 產生 icns
rm -rf build/icon.iconset && mkdir -p build/icon.iconset
for s in 16 32 64 128 256 512; do
  sips -z $s $s assets/icon.png --out build/icon.iconset/icon_${s}x${s}.png >/dev/null
  sips -z $((s*2)) $((s*2)) assets/icon.png --out build/icon.iconset/icon_${s}x${s}@2x.png >/dev/null
done
iconutil -c icns build/icon.iconset -o assets/icon.icns

.venv/bin/pyinstaller --noconfirm --clean --windowed --name "股東會紀念品" \
  --icon assets/icon.icns --add-data "assets/icon.png:assets" \
  --osx-bundle-identifier local.shareholder.souvenirs app_main.py
echo "完成：dist/股東會紀念品.app（資料存於 ~/Library/Application Support/ShareholderSouvenirs）"
