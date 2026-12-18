#!/usr/bin/env python3
"""HelmOPC 图标全家生成器（v0.9.2，用户 2026-12-18 钦点母本：金色舵轮 + 深海军蓝圆角磁贴，1024 JPEG）。

母本：scripts/assets/icon-master-1024.jpg（原图）；本脚本裁出磁贴、做圆角透明 alpha，产出：
  scripts/assets/icon-master-512.png          母本 RGBA（圆角透明，512）
  ui/public/icons/icon-512.png / icon-192.png  PWA（圆角透明，直接缩放）
  ui/public/icons/apple-touch-icon.png 180     全幅不透明（iOS 自己套圆角）
  ui/public/icons/icon-maskable-512.png        全幅海军蓝底 + 磁贴 82% 居中（Android 任意形状裁切）
  ui/public/favicon.svg                        内嵌 64px PNG 的 SVG 壳（老引用兼容）
  docs/assets/logo.svg / logo-dark.svg         README 字标：图标 144 + 文字（明/暗）
  site/assets/logo-64.png / logo-32.png         官网导航/页脚/favicon
  desktop/shell/src-tauri/icons/icon.png / icon.ico / icon.icns   桌面（macOS 按苹果模板留白 80%）
  release/nginx/login.html                     内嵌 48px base64（登录页零外部资源）

用法：python3 scripts/gen_icons_helm.py [--dry]"""
import base64
import io
import pathlib
import sys

from PIL import Image, ImageChops, ImageDraw, ImageStat

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "scripts/assets/icon-master-1024.jpg"
DRY = "--dry" in sys.argv
written: list[str] = []


def save(img: Image.Image, path: pathlib.Path, **kw) -> None:
    if DRY:
        written.append(f"{path.relative_to(ROOT)} {img.size} {img.mode}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, **kw)
    written.append(f"{path.relative_to(ROOT)} {img.size} {img.mode}")


def png_bytes(img: Image.Image) -> bytes:
    b = io.BytesIO()
    img.save(b, format="PNG", optimize=True)
    return b.getvalue()


def main() -> None:
    src = Image.open(SRC).convert("RGB")
    r, g, b = src.split()
    darkest = ImageChops.darker(ImageChops.darker(r, g), b)      # 每像素最暗通道
    dark = darkest.point(lambda v: 255 if v < 110 else 0)        # 磁贴（深海军蓝）像素；白底/浅灰阴影不算
    x0, y0, x1, y1 = dark.getbbox()
    side = max(x1 - x0, y1 - y0)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    left, top = cx - side // 2, cy - side // 2
    tile = src.crop((left, top, left + side, top + side))
    # 圆角半径：磁贴最上一行的首个深色像素到左边缘的距离
    top_row = dark.crop((x0, y0, x1, y0 + 1)).getbbox()
    radius = (top_row[0] if top_row else side // 4) + 2
    radius = max(8, min(radius, side // 3))
    # 超采样圆角遮罩
    ss = 4
    mask = Image.new("L", (side * ss, side * ss), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, side * ss - 1, side * ss - 1), radius=radius * ss, fill=255)
    mask = mask.resize((side, side), Image.LANCZOS)
    master = tile.convert("RGBA")
    master.putalpha(mask)
    # 海军蓝底色：磁贴内暗像素的中位数（舵轮是金色亮色，不参与）
    # 海军蓝底色：磁贴内「三通道都暗」的像素（排除金色舵轮——它的蓝通道也暗但红通道高）
    brightest = ImageChops.lighter(ImageChops.lighter(r, g), b)
    navy_mask = brightest.point(lambda v: 255 if v < 90 else 0).crop((left, top, left + side, top + side))
    mean = ImageStat.Stat(tile, mask=navy_mask).mean
    navy = tuple(int(v) for v in mean)
    print(f"tile side={side} radius={radius} ({radius / side:.0%}) navy={navy}")

    # PWA / 母本
    m512 = master.resize((512, 512), Image.LANCZOS)
    save(m512, ROOT / "scripts/assets/icon-master-512.png")
    save(m512, ROOT / "ui/public/icons/icon-512.png")
    save(master.resize((192, 192), Image.LANCZOS), ROOT / "ui/public/icons/icon-192.png")
    # 全幅不透明（apple-touch）与 maskable（磁贴 82% 居中于海军蓝底）
    for size, frac, out in ((180, 1.0, "apple-touch-icon.png"), (512, 0.82, "icon-maskable-512.png")):
        bg = Image.new("RGBA", (size, size), navy + (255,))
        t = master.resize((int(size * frac), int(size * frac)), Image.LANCZOS)
        bg.paste(t, ((size - t.width) // 2, (size - t.height) // 2), t)
        save(bg.convert("RGB"), ROOT / "ui/public/icons" / out)
    # 官网 / favicon
    save(master.resize((64, 64), Image.LANCZOS), ROOT / "site/assets/logo-64.png")
    save(master.resize((32, 32), Image.LANCZOS), ROOT / "site/assets/logo-32.png")
    fav = base64.b64encode(png_bytes(master.resize((64, 64), Image.LANCZOS))).decode()
    save_text(ROOT / "ui/public/favicon.svg",
              f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64" role="img" aria-label="HelmOPC">'
              f'<image width="64" height="64" href="data:image/png;base64,{fav}"/></svg>\n')
    # README 字标（明/暗）：图标 144 + 文字
    icon_b64 = base64.b64encode(png_bytes(master.resize((180, 180), Image.LANCZOS))).decode()
    for name, fg, sub in (("logo.svg", "#111827", "#6B7280"), ("logo-dark.svg", "#F3F4F6", "#9CA3AF")):
        save_text(ROOT / "docs/assets" / name,
                  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 660 160" width="660" height="160" role="img" aria-label="HelmOPC logo">\n'
                  '  <!-- symbol: gold ship\'s wheel on a navy tile（2026-12-18 用户钦点母本，scripts/gen_icons_helm.py 生成） -->\n'
                  f'  <image x="0" y="8" width="144" height="144" href="data:image/png;base64,{icon_b64}"/>\n'
                  '  <text x="176" y="94" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="64" font-weight="700" '
                  f'fill="{fg}">HelmOPC</text>\n'
                  '  <text x="180" y="130" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="21" letter-spacing="0.5" '
                  f'fill="{sub}">agent engine · one-person company ops</text>\n'
                  '</svg>\n')
    # 桌面：png/ico 用磁贴满幅圆角；icns 按苹果模板留白（磁贴 80% 居中，透明）
    save(master.resize((512, 512), Image.LANCZOS), ROOT / "desktop/shell/src-tauri/icons/icon.png")
    ico = master.resize((256, 256), Image.LANCZOS)
    if not DRY:
        (ROOT / "desktop/shell/src-tauri/icons").mkdir(parents=True, exist_ok=True)
        ico.save(ROOT / "desktop/shell/src-tauri/icons/icon.ico", format="ICO",
                 sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
        written.append("desktop/shell/src-tauri/icons/icon.ico multi")
    big = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    t = master.resize((820, 820), Image.LANCZOS)
    big.paste(t, (102, 102), t)
    if not DRY:
        big.save(ROOT / "desktop/shell/src-tauri/icons/icon.icns", format="ICNS")
        written.append("desktop/shell/src-tauri/icons/icon.icns 1024")
    else:
        written.append("desktop/shell/src-tauri/icons/icon.icns 1024 (dry)")
    # 登录页：内嵌 48px
    if not DRY:
        lp = ROOT / "release/nginx/login.html"
        html = lp.read_text(encoding="utf-8")
        b64 = base64.b64encode(png_bytes(master.resize((96, 96), Image.LANCZOS))).decode()
        img = f'<img class="logo" src="data:image/png;base64,{b64}" width="48" height="48" alt="" />'
        import re
        html = re.sub(r'<img class="logo" src="data:image/png;base64,[^"]+" width="48" height="48" alt="" />\n?', "", html)
        assert html.count("<h1>HelmOPC</h1>") == 1
        html = html.replace("<h1>HelmOPC</h1>", img + "\n  <h1>HelmOPC</h1>")
        if ".logo{" not in html:
            html = html.replace("h1 { font-size: 15px; font-weight: 700; margin-bottom: 4px; }",
                                "h1 { font-size: 15px; font-weight: 700; margin-bottom: 4px; }\n  .logo { display: block; margin: 0 auto 10px; border-radius: 12px; }")
        lp.write_text(html, encoding="utf-8")
        written.append("release/nginx/login.html logo inlined")


def save_text(path: pathlib.Path, text: str) -> None:
    if DRY:
        written.append(f"{path.relative_to(ROOT)} text {len(text)}B")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    written.append(f"{path.relative_to(ROOT)} text {len(text)}B")


if __name__ == "__main__":
    main()
    print("\n".join(written))
