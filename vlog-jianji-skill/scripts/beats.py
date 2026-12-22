#!/usr/bin/env python3
"""找一首歌的拍点和每小节第一拍。

用法：python3 beats.py 歌曲文件 beats.json
AI 听不到声音，这里只是信号分析：结果要请用户对着歌核对。
"""
import json
import subprocess
import sys

import numpy as np

if len(sys.argv) != 3:
    sys.exit(__doc__)
SR, N, HOP = 22050, 2048, 256
FPS = SR / HOP

raw = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-ac", "1", "-ar", str(SR),
                      "-f", "f32le", "-"], capture_output=True).stdout
x = np.frombuffer(raw, np.float32)
if len(x) < SR * 5:
    sys.exit("音频太短或读不出来（至少 5 秒）")

# 前面补半窗，让第 i 帧的中心正好在 i*HOP
x = np.pad(x, (N // 2, N // 2))
win = np.hanning(N).astype(np.float32)
frames = np.lib.stride_tricks.sliding_window_view(x, N)[::HOP]
S = np.concatenate([np.abs(np.fft.rfft(frames[i:i + 1024] * win, axis=1)).astype(np.float32)
                    for i in range(0, len(frames), 1024)])
freq = np.fft.rfftfreq(N, 1 / SR)

# 起音强度：对数谱的正向变化
L = np.log1p(S * 10)
flux = np.maximum(np.diff(L, axis=0, prepend=L[:1]), 0).sum(1)
k = int(FPS)
flux = np.maximum(flux - np.convolve(flux, np.ones(k) / k, "same"), 0)
flux /= flux.std() + 1e-9

# 速度：自相关，偏好 120 BPM 附近
ac = np.correlate(flux, flux, "full")[len(flux) - 1:]
lags = np.arange(int(FPS * 60 / 200), int(FPS * 60 / 60))
period = lags[np.argmax(ac[lags] * np.exp(-0.5 * (np.log2(FPS * 60 / lags / 120) / 0.9) ** 2))]

# 动态规划逐拍跟踪：速度轻微浮动也能跟上
score, back = flux.copy(), np.full(len(flux), -1)
off = np.arange(-2 * period, -period // 2)
pen = -100 * np.log(-off / period) ** 2
for i in range(2 * period, len(flux)):
    c = score[i + off] + pen
    b = int(np.argmax(c))
    score[i] += c[b]
    back[i] = i + off[b]
i = len(flux) - period + int(np.argmax(score[-period:]))
beats = []
while i >= 0:
    beats.append(i)
    i = back[i]
beats = beats[::-1]
while beats[0] - period >= 0:  # 补上开头还没进入跟踪的几拍
    beats.insert(0, beats[0] - period)
beats = np.array(beats)

# 小节第一拍：低频底鼓 + 和弦变化最大的那个相位（按 4/4 拍）
low = S[:, (freq > 30) & (freq < 120)].sum(1)
band = (freq > 100) & (freq < 2000)
pc = np.round(12 * np.log2(freq[band] / 440)).astype(int) % 12
chroma = np.stack([S[:, band][:, pc == p].sum(1) for p in range(12)], 1)
seg = np.stack([chroma[a:b].mean(0) for a, b in zip(beats[:-1], beats[1:])])
seg /= np.linalg.norm(seg, axis=1, keepdims=True) + 1e-9
change = np.r_[0, 1 - (seg[1:] * seg[:-1]).sum(1)]
kick = np.array([low[b:b + 6].max() for b in beats[:-1]])
norm = lambda a: (a - a.mean()) / (a.std() + 1e-9)
total = norm(kick) + norm(change)
phase = [float(total[p::4].mean()) for p in range(4)]
first = int(np.argmax(phase))
rank = sorted(phase, reverse=True)

# 起音刚进入分析窗时变化量就到峰值，比真实位置早约 1/4 窗，补回来
times = beats / FPS + N / 4 / SR
# 每 4 小节的相对音量，用来找副歌
vol = [round(float(np.sqrt((S[beats[j]:beats[min(j + 16, len(beats) - 1)]] ** 2).mean())), 3)
       for j in range(first, len(beats) - 1, 16)]
json.dump({"bpm": round(60 / float(np.median(np.diff(times))), 1),
           "beats": [round(float(t), 3) for t in times],
           "downbeat_index": first,
           "downbeat_confidence": "高" if rank[0] - rank[1] > 0.5 else "低，请用户核对",
           "loudness_per_4_bars": vol},
          open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"约 {60 / np.median(np.diff(times)):.1f} BPM，{len(times)} 拍，"
      f"第一个小节起点在 {times[first]:.2f} 秒")
print("每 4 小节的音量（找副歌用）：", vol)
