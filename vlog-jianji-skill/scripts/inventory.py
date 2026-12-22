#!/usr/bin/env python3
"""盘点素材：每段截 3 帧拼成预览图，并列出时长、画幅、拍摄时间。

用法：python3 inventory.py 素材文件夹 输出文件夹
输出：inventory.csv，sheet_01.jpg、sheet_02.jpg……（每页 10 段，左上角是编号）
"""
import csv
import os
import sys

import cv2
import numpy as np

from common import VIDEO_EXT, grab, imwrite, probe

if len(sys.argv) != 3:
    sys.exit(__doc__)
src, out = sys.argv[1:]
os.makedirs(out, exist_ok=True)

files = sorted(os.path.join(d, f) for d, _, fs in os.walk(src) for f in fs
               if f.lower().endswith(VIDEO_EXT) and not f.startswith("."))
if not files:
    sys.exit("没有找到视频文件")

W, H = 320, 180
rows, strips = [], []
for n, f in enumerate(files, 1):
    p = probe(f)
    rows.append([n, os.path.relpath(f, src), f"{p['dur']:.1f}", f"{p['w']}x{p['h']}",
                 f"{p['fps']:.0f}", "有" if p["audio"] else "无", p["date"]])
    cells = []
    for k in (0.1, 0.5, 0.9):
        cell = np.zeros((H, W, 3), np.uint8)
        im = grab(f, p["dur"] * k, W)
        if im is not None:
            s = min(W / im.shape[1], H / im.shape[0])
            im = cv2.resize(im, (int(im.shape[1] * s), int(im.shape[0] * s)))
            y, x = (H - im.shape[0]) // 2, (W - im.shape[1]) // 2
            cell[y:y + im.shape[0], x:x + im.shape[1]] = im
        cells.append(cell)
    strip = np.hstack(cells)
    label = f"#{n}  {p['dur']:.1f}s"
    cv2.putText(strip, label, (8, 26), 0, 0.75, (0, 0, 0), 5)
    cv2.putText(strip, label, (8, 26), 0, 0.75, (0, 255, 255), 2)
    strips.append(strip)

for i in range(0, len(strips), 10):
    page = strips[i:i + 10]
    if len(page) % 2:
        page.append(np.zeros_like(page[0]))
    grid = np.vstack([np.hstack(page[j:j + 2]) for j in range(0, len(page), 2)])
    imwrite(os.path.join(out, f"sheet_{i // 10 + 1:02d}.jpg"), grid)

with open(os.path.join(out, "inventory.csv"), "w", newline="", encoding="utf-8-sig") as fh:
    w = csv.writer(fh)
    w.writerow(["编号", "文件", "时长秒", "画幅", "帧率", "声音", "拍摄时间"])
    w.writerows(rows)
print(f"{len(files)} 段素材，共 {sum(float(r[2]) for r in rows) / 60:.1f} 分钟 → {out}")
