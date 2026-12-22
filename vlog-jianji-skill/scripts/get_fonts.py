#!/usr/bin/env python3
"""下载剪辑用的免费字体（均为 SIL OFL 1.1 许可，可商用）。

用法：python3 get_fonts.py 字体文件夹
渲染时把同一个文件夹写进 project.json 的 "fonts"。
"""
import os
import sys
import urllib.request

G = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONTS = {
    "LXGWWenKai-Regular.ttf": ("https://github.com/lxgw/LxgwWenKai/releases/download/"
                               "v1.522/LXGWWenKai-Regular.ttf"),
    "ZCOOLKuaiLe-Regular.ttf": G + "zcoolkuaile/ZCOOLKuaiLe-Regular.ttf",
    "PlayfairDisplay-Italic.ttf": G + "playfairdisplay/PlayfairDisplay-Italic%5Bwght%5D.ttf",
    "Caveat.ttf": G + "caveat/Caveat%5Bwght%5D.ttf",
    "Lato-Regular.ttf": G + "lato/Lato-Regular.ttf",
}
if len(sys.argv) != 2:
    sys.exit(__doc__)
os.makedirs(sys.argv[1], exist_ok=True)
bad = 0
for name, url in FONTS.items():
    dst = os.path.join(sys.argv[1], name)
    if os.path.exists(dst):
        print("已有", name)
        continue
    try:
        urllib.request.urlretrieve(url, dst + ".part")
        os.replace(dst + ".part", dst)
        print("下载", name)
    except OSError as e:
        bad += 1
        print(f"失败 {name}：{e}\n  可手动下载：{url}")
sys.exit(bool(bad))
