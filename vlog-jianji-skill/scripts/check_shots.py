#!/usr/bin/env python3
"""逐镜头检查剪辑清单，渲染前必跑。

用法：python3 check_shots.py project.json 输出文件夹
- 每个镜头用到的区间每 0.5 秒抽一帧，排成一条（要一帧帧看）
- 测曝光、晃动、竖线倾斜，超出范围的标 “?”
- 查重复镜头、超出素材长度、字幕读不完
数值只是提示，最后以看图为准。
"""
import os
import sys

import cv2
import numpy as np

from common import grab, imwrite, probe
from render import load, reading_speed

if len(sys.argv) != 3:
    sys.exit(__doc__)
prj = load(sys.argv[1])
out = sys.argv[2]
os.makedirs(out, exist_ok=True)


def shake(path, t, dur):
    """相邻帧位移的抖动（去掉匀速运动），单位：画面宽度的千分比"""
    import subprocess
    w, h = 240, 136
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-t", str(min(dur, 6)), "-i", path,
                          "-vf", f"fps=15,scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    if len(f) < 6:
        return 0.0
    win = cv2.createHanningWindow((w, h), cv2.CV_32F)
    d = np.array([cv2.phaseCorrelate(a, b, win)[0] for a, b in zip(f[:-1], f[1:])])
    return float(np.abs(np.diff(d, axis=0)).mean() / w * 1000)


def tilt(img):
    """接近竖直的长线的中位角度；线太少时返回 None"""
    e = cv2.Canny(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 60, 160)
    ls = cv2.HoughLinesP(e, 1, np.pi / 720, 50, minLineLength=img.shape[0] // 5, maxLineGap=6)
    if ls is None:
        return None
    a = [np.degrees(np.arctan2(x2 - x1, y1 - y2)) for x1, y1, x2, y2 in ls.reshape(-1, 4)]
    a = [(v + 90) % 180 - 90 for v in a]
    a = [v for v in a if abs(v) < 8]
    return float(np.median(a)) if len(a) >= 4 else None


used, warn = [], []
for n, s in enumerate(prj["shots"], 1):
    if "src" not in s:
        continue
    span = s["dur"] * s["speed"]
    info = probe(s["src"])
    tag = f"镜头 {n}（{os.path.basename(s['src'])} {s['in']:.1f}s 起）"
    if s["in"] + span > info["dur"] + 0.05:
        warn.append(f"{tag}：素材只有 {info['dur']:.1f}s，不够用到 {s['in'] + span:.1f}s")
    for m, src, a, b in used:
        if src == s["src"] and min(b, s["in"] + span) - max(a, s["in"]) > 0.2 and not s.get("reuse"):
            warn.append(f"{tag}：和镜头 {m} 用了同一段画面")
    used.append((n, s["src"], s["in"], s["in"] + span))
    cps = reading_speed(s)
    if cps > 7:
        warn.append(f"{tag}：字幕每秒 {cps:.1f} 字，读不完（上限 7）")

    ims = [im for im in (grab(s["src"], s["in"] + t, 320) for t in np.arange(0, span, 0.5))
           if im is not None]
    if not ims:
        warn.append(f"{tag}：读不到画面")
        continue
    lum = float(np.mean([cv2.cvtColor(i, cv2.COLOR_BGR2GRAY).mean() for i in ims]))
    clip = float(np.mean([(i.min(2) > 250).mean() for i in ims])) * 100
    sh = shake(s["src"], s["in"], span)
    tl = tilt(grab(s["src"], s["in"] + span / 2, 960))
    flags = []
    if clip > 8:
        flags.append(f"过曝 {clip:.0f}%")
    if lum < 45:
        flags.append(f"偏暗 {lum:.0f}")
    if sh > 6:
        flags.append(f"晃动 {sh:.1f}")
    if tl is not None and abs(tl) > 1:
        flags.append(f"竖线偏 {tl:+.1f} 度")
    if flags:
        warn.append(f"{tag}：" + "，".join(flags) + " ?")
    while len(ims) % 8:
        ims.append(np.zeros_like(ims[0]))
    grid = np.vstack([np.hstack(ims[i:i + 8]) for i in range(0, len(ims), 8)])
    imwrite(os.path.join(out, f"shot_{n:03d}.jpg"), grid)

print("\n".join(warn) if warn else "数值检查没有发现问题")
print(f"\n逐帧图在 {out}：请每张都看，找挡镜头的手和衣服、入画的相机、露脸、收机器时下移的画面。")
