"""几个脚本共用的小工具。只依赖 ffmpeg / ffprobe。"""
import json
import os
import subprocess
import sys

VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mts", ".webm")


def run(cmd):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if p.returncode:
        sys.exit("命令失败：\n" + " ".join(map(str, cmd)) + "\n" + p.stderr[-2500:])
    return p


def probe(path):
    """返回 dict：dur, w, h（已考虑手机竖拍的旋转标记）, fps, audio, date"""
    if not os.path.exists(path):
        sys.exit(f"找不到文件：{path}")
    j = json.loads(run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                        "-of", "json", path]).stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), None)
    out = {
        "dur": float(j["format"].get("duration", 0)),
        "audio": any(s["codec_type"] == "audio" for s in j["streams"]),
        "date": j["format"].get("tags", {}).get("creation_time", ""),
        "w": 0, "h": 0, "fps": 0.0,
    }
    if v:
        w, h = v["width"], v["height"]
        rot = next((d["rotation"] for d in v.get("side_data_list", []) if "rotation" in d), 0)
        if abs(int(rot)) % 180 == 90:
            w, h = h, w
        a, b = v["r_frame_rate"].split("/")
        out.update(w=w, h=h, fps=float(a) / float(b or 1))
    return out


def grab(path, t, width=480):
    """跳读一帧，返回 BGR 图；-ss 放在 -i 前，4K 素材也快。读不到返回 None。"""
    import cv2
    import numpy as np
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", path,
                        "-frames:v", "1", "-vf", f"scale={width}:-2",
                        "-f", "image2pipe", "-c:v", "bmp", "-"], capture_output=True)
    if not p.stdout:
        return None
    return cv2.imdecode(np.frombuffer(p.stdout, np.uint8), cv2.IMREAD_COLOR)


def imwrite(path, img):
    """cv2.imwrite 在 Windows 上写不了中文路径，这里绕开。"""
    import cv2
    ok, buf = cv2.imencode(os.path.splitext(path)[1], img)
    if not ok:
        sys.exit(f"写图失败：{path}")
    buf.tofile(path)
