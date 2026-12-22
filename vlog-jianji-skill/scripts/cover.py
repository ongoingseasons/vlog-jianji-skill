#!/usr/bin/env python3
"""拼图封面。

竖版 3:4（小红书 1080×1440，三张横图上下拼，字直接压在中间图上）：
  python3 cover.py 封面_竖.jpg --title "中文标题" --en "English line" --fonts fonts 图1 图2 图3
横版 16:9（B站/YouTube 1920×1080，四宫格，中间一张手账卡片）：
  python3 cover.py 封面_横.jpg --title "中文标题" --en "English line" --fonts fonts 图1 图2 图3 图4

图片可以带裁切中心，写成 图.jpg@0.5,0.3（左右、上下，0-1）；歪的图写 图.jpg@0.5,0.5,-2.6（第三个数是顺时针旋转度数）。
"""
import argparse
import math
import os
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("out")
ap.add_argument("images", nargs="+")
ap.add_argument("--title", required=True)
ap.add_argument("--en", default="")
ap.add_argument("--fonts", default="fonts")
a = ap.parse_args()
if len(a.images) not in (3, 4):
    sys.exit("放 3 张图出竖版，4 张图出横版")
tall = len(a.images) == 3
W, H, GAP = (1080, 1440, 10) if tall else (1920, 1080, 12)


def font(name, size):
    path = os.path.join(a.fonts, name)
    if not os.path.exists(path):
        sys.exit(f"缺字体 {path}，先跑 get_fonts.py")
    return ImageFont.truetype(path, size)


def fit(name, text, size, width):
    while size > 20 and font(name, size).getlength(text) > width:
        size -= 2
    return font(name, size)


def tile(spec, w, h):
    path, _, pos = spec.rpartition("@") if "@" in spec else (spec, "", "")
    v = [float(x) for x in pos.split(",")] if pos else []
    v += [0.5, 0.5, 0][len(v):]
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if v[2]:
        r = abs(math.radians(v[2]))
        z = 1 + r * max(im.width / im.height, im.height / im.width)
        cw, ch = im.width / z, im.height / z
        x, y = (im.width - cw) / 2, (im.height - ch) / 2
        im = im.rotate(-v[2], Image.BICUBIC).crop((int(x), int(y), int(x + cw), int(y + ch)))
    return ImageOps.fit(im, (w, h), Image.LANCZOS, centering=(v[0], v[1]))


cv = Image.new("RGB", (W, H), "#F6F0E4")
if tall:
    h = (H - 2 * GAP) // 3
    for i, s in enumerate(a.images):
        cv.paste(tile(s, W, h), (0, i * (h + GAP)))
else:
    w, h = (W - GAP) // 2, (H - GAP) // 2
    for i, s in enumerate(a.images):
        cv.paste(tile(s, w, h), (i % 2 * (w + GAP), i // 2 * (h + GAP)))
# 略暖 + 轻颗粒
r, g, b = ImageEnhance.Color(cv).enhance(1.05).split()
cv = Image.merge("RGB", (r.point(lambda v: min(int(v * 1.03), 255)), g, b.point(lambda v: int(v * 0.96))))
cv = Image.blend(cv, Image.effect_noise((W, H), 40).convert("RGB"), 0.04)

cx, cy = W // 2, H // 2
box = int(W * (0.86 if tall else 0.46))
zh = fit("ZCOOLKuaiLe-Regular.ttf" if tall else "LXGWWenKai-Regular.ttf", a.title, 130 if tall else 84, box)
en = fit("ZCOOLKuaiLe-Regular.ttf" if tall else "PlayfairDisplay-Italic.ttf", a.en or " ", 68 if tall else 60, box)
gap = zh.size * 0.62
ye, yz = (cy - gap, cy + en.size * 0.55) if a.en else (cy, cy)
if tall:
    # 不加底色：两层阴影 + 深棕描边，亮的画面上也看得清
    sh = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(sh)
    for t, f, y in ((a.en, en, ye), (a.title, zh, yz)):
        d.text((cx, y + 5), t, font=f, fill=255, anchor="mm", stroke_width=6)
    for radius, k in ((26, 0.8), (7, 0.75)):
        cv.paste("#1E120A", (0, 0), sh.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: int(v * k)))
    d = ImageDraw.Draw(cv)
    d.text((cx, ye), a.en, font=en, fill="#FFE08A", anchor="mm", stroke_width=4, stroke_fill="#3A2416")
    d.text((cx, yz), a.title, font=zh, fill="white", anchor="mm", stroke_width=6, stroke_fill="#3A2416")
else:
    cw = int(max(zh.getlength(a.title), en.getlength(a.en))) + 140
    ch = int(zh.size + (en.size * 1.5 if a.en else 0)) + 110
    r = (cx - cw // 2, cy - ch // 2, cx + cw // 2, cy + ch // 2)
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rounded_rectangle([r[0], r[1] + 10, r[2], r[3] + 10], 18, fill=120)
    cv.paste("black", (0, 0), sh.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(cv)
    d.rounded_rectangle(r, 18, fill="#F6F0E4")
    d.text((cx, ye), a.en, font=en, fill="#C4633F", anchor="mm")
    d.text((cx, yz), a.title, font=zh, fill="#4A3428", anchor="mm")
    for x, y, c in ((r[0] + 20, r[1] + 10, "#E3C48A"), (r[2] - 20, r[3] - 10, "#A9CDBB")):
        t = Image.new("RGBA", (170, 48), c)
        t.putalpha(215)
        t = t.rotate(28, expand=True, resample=Image.BICUBIC)
        cv.paste(t, (x - t.width // 2, y - t.height // 2), t)
cv.save(a.out, quality=93)
print("封面 →", a.out)
