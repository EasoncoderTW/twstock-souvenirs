"""產生 App logo：assets/icon.png / icon.ico（icns 由 build_macos.sh 用 iconutil 產生）。"""
from pathlib import Path
from PIL import Image, ImageDraw

S = 2048  # 超取樣
out = Path(__file__).resolve().parent.parent / "assets"


def grad(size, c1, c2):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * size)
            px[x, y] = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
    return img


def make():
    bg = grad(256, (24, 94, 100), (16, 42, 74)).resize((S, S), Image.BILINEAR)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((100, 100, S - 100, S - 100), radius=440, fill=255)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    img.paste(bg, (0, 0), mask)
    d = ImageDraw.Draw(img)

    # 上升趨勢線 + 箭頭（金色）
    gold = (255, 196, 70)
    pts = [(420, 610), (700, 470), (880, 550), (1250, 290)]
    d.line(pts, fill=gold, width=64, joint="curve")
    for x, y in pts:
        d.ellipse((x - 32, y - 32, x + 32, y + 32), fill=gold)
    d.polygon([(1340, 240), (1130, 240), (1340, 450)], fill=gold)

    # 禮物盒
    cream, ribbon, shade = (250, 244, 232), (226, 70, 70), (226, 216, 198)
    bx0, bx1, by0, by1 = 520, 1528, 1080, 1700
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=50, fill=cream)           # 盒身
    d.rounded_rectangle((bx0, by0, bx1, by0 + 110), radius=0, fill=shade)
    d.rounded_rectangle((470, 900, 1578, 1080), radius=50, fill=cream)         # 盒蓋
    d.rectangle((470, 1030, 1578, 1080), fill=shade)
    cx = S // 2
    d.rectangle((cx - 80, 900, cx + 80, by1), fill=ribbon)                      # 緞帶
    # 蝴蝶結
    d.ellipse((cx - 330, 640, cx - 20, 930), outline=ribbon, width=84)
    d.ellipse((cx + 20, 640, cx + 330, 930), outline=ribbon, width=84)
    d.ellipse((cx - 85, 840, cx + 85, 1010), fill=ribbon)
    return img.resize((1024, 1024), Image.LANCZOS)


if __name__ == "__main__":
    out.mkdir(exist_ok=True)
    img = make()
    img.save(out / "icon.png")
    img.save(out / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    print("ok")
