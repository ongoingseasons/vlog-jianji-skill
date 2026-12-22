#!/usr/bin/env python3
"""给路人的脸打码（两遍），或扫描成片找漏网的脸。

打码：python3 face_blur.py blur 输入.mp4 输出.mp4 [--keep x,y,w,h]
扫描：python3 face_blur.py scan 成片.mp4 输出图.jpg

--keep：画面里这个区域（像素）不打码，可写多次，用于已征得同意出镜的人。
只检测“哪里有脸”，不识别是谁。检测一定会有漏的：导出后要跑 scan 并人工看一遍。
"""
import argparse
import os
import subprocess
import sys
import urllib.request

import cv2
import numpy as np

from common import imwrite, probe, run

URL = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
       "face_detection_yunet/face_detection_yunet_2023mar.onnx")
MODEL = os.path.join(os.path.expanduser("~"), ".cache", "vlog-jianji", "yunet.onnx")


def detector(w, h, conf):
    if not os.path.exists(MODEL):
        os.makedirs(os.path.dirname(MODEL), exist_ok=True)
        try:
            urllib.request.urlretrieve(URL, MODEL + ".part")
        except OSError as e:
            sys.exit(f"人脸检测模型下载失败（{e}）。\n请手动下载 {URL}\n放到 {MODEL}")
        os.replace(MODEL + ".part", MODEL)
    return cv2.FaceDetectorYN.create(MODEL, "", (w, h), conf, 0.3, 500)


def frames(path, w, h):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo",
                          "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    size = w * h * 3
    while len(b := p.stdout.read(size)) == size:
        yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    p.wait()


def find(det, img, scale):
    im = cv2.resize(img, None, fx=scale, fy=scale) if scale != 1 else img
    det.setInputSize((im.shape[1], im.shape[0]))
    r = det.detect(im)[1]
    return [] if r is None else [(*(f[:4] / scale), f[-1]) for f in r]


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("mode", choices=["blur", "scan"])
ap.add_argument("src")
ap.add_argument("dst")
ap.add_argument("--keep", action="append", default=[])
ap.add_argument("--conf", type=float, default=0.5)
ap.add_argument("--all", action="store_true", help="把握不大的检测也全部打码；scan 发现漏打时用，可能误打到树和灯")
a = ap.parse_args()

info = probe(a.src)
W, H, fps = info["w"], info["h"], info["fps"]
# 远处的小脸要放大才找得到；大画面则缩小以加快速度
scale = min(1.5, 2200 / W)
det = detector(W, H, a.conf)

if a.mode == "scan":
    tiles, step = [], max(int(round(fps / 4)), 1)
    for i, f in enumerate(frames(a.src, W, H)):
        if i % step:
            continue
        for x, y, w, h, _ in find(det, f, scale):
            m = 0.4 * max(w, h)
            c = f[int(max(y - m, 0)):int(y + h + m), int(max(x - m, 0)):int(x + w + m)]
            if c.size:
                c = cv2.resize(c, (120, 120))
                cv2.putText(c, f"{i / fps:.1f}s", (4, 115), 0, 0.5, (0, 255, 255), 1)
                tiles.append(c)
    if not tiles:
        sys.exit("没有扫到脸（仍建议自己看一遍人多的镜头）")
    while len(tiles) % 12:
        tiles.append(np.zeros((120, 120, 3), np.uint8))
    imwrite(a.dst, np.vstack([np.hstack(tiles[i:i + 12]) for i in range(0, len(tiles), 12)]))
    print(f"扫到的脸已拼成 {a.dst}，请逐个看：清楚能认出来的就是漏打的")
    sys.exit()

if os.path.abspath(a.src) == os.path.abspath(a.dst):
    sys.exit("输出不能覆盖原文件")
keep = [tuple(map(float, k.split(","))) for k in a.keep]
kept = lambda b: any(k[0] <= b[0] + b[2] / 2 <= k[0] + k[2] and k[1] <= b[1] + b[3] / 2 <= k[1] + k[3]
                     for k in keep)

# 第一遍：逐帧检测
boxes = [[b for b in find(det, f, scale) if not kept(b)] for f in frames(a.src, W, H)]
R = int(fps / 2)
# 把握不大的框，只有前后 1 秒内、位置相近处有过一次把握大的检测才算数，免得把树和灯打上码
if not a.all:
    sure = [[b for b in fr if b[4] >= 0.8] for fr in boxes]
    near = lambda b, c: (abs(b[0] + b[2] / 2 - c[0] - c[2] / 2) < 1.5 * max(b[2], c[2])
                         and abs(b[1] + b[3] / 2 - c[1] - c[3] / 2) < 1.5 * max(b[3], c[3])
                         and 0.5 < b[2] / c[2] < 2)
    boxes = [[b for b in fr if b[4] >= 0.8 or any(near(b, c) for g in sure[max(i - 2 * R, 0):i + 2 * R + 1] for c in g)]
             for i, fr in enumerate(boxes)]
# 第二遍：前后约半秒内检测到的框一起打码，补上单帧漏检
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                        "-s", f"{W}x{H}", "-r", f"{fps:.6f}", "-i", "-", "-i", a.src,
                        "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "16", "-preset", "fast",
                        "-pix_fmt", "yuv420p", "-c:a", "copy", a.dst], stdin=subprocess.PIPE)
for i, f in enumerate(frames(a.src, W, H)):
    f = f.copy()
    for b in [b for fr in boxes[max(i - R, 0):i + R + 1] for b in fr]:
        x, y, w, h, _ = b
        x0, y0 = int(max(x - w * .25, 0)), int(max(y - h * .25, 0))
        x1, y1 = int(min(x + w * 1.25, W)), int(min(y + h * 1.25, H))
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        roi = f[y0:y1, x0:x1]
        m = cv2.resize(cv2.resize(roi, (6, 6), interpolation=cv2.INTER_AREA),
                       (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST)
        f[y0:y1, x0:x1] = cv2.GaussianBlur(m, (0, 0), max((x1 - x0) / 12, 1))
    enc.stdin.write(f.tobytes())
enc.stdin.close()
if enc.wait():
    sys.exit("编码失败")
print(f"{sum(map(bool, boxes))} / {len(boxes)} 帧检测到脸，已打码 → {a.dst}")
