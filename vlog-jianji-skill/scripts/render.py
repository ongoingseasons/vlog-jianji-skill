#!/usr/bin/env python3
"""按剪辑清单（project.json）渲染成片。清单格式见 references/project-format.md。

用法：
  python3 render.py project.json 输出.mp4              渲染镜头并导出
  python3 render.py project.json 输出.mp4 --budget 120  最多渲染 120 秒就停，再跑一次会接着渲
  python3 render.py project.json 输出目录 --stills       只出每个镜头一张带字幕的定格，给用户确认样式

同时输出：输出.srt（双语字幕）、输出_预览540p.mp4、输出_清单.txt
已渲染的镜头会缓存，只有改过参数的镜头才重渲。不会覆盖已有的成片。
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time

from common import probe, run

# 调色：先套整套参数，再和原片按 MIX 混合，避免滤镜过重
GRADES = {
    "none": "",
    "bright": "eq=brightness=0.03:contrast=1.03:saturation=1.08",
    "soft": "curves=all='0/0.06 0.5/0.52 1/0.98',colorbalance=rh=.04:bh=-.03,eq=contrast=0.97:saturation=1.08",
    "day": "eq=brightness=0.02:contrast=1.0:saturation=1.08",
    "neon": "eq=contrast=1.10:saturation=1.14:brightness=-0.02",
    "indoor": "eq=brightness=0.03:contrast=1.0:saturation=1.07",
    "warmbar": "colorbalance=rm=.06:bm=-.06:rh=.03:bh=-.04,eq=brightness=-0.03:contrast=1.04:saturation=1.15",
    "night": "eq=contrast=1.05:saturation=1.08",
}
MIX = 0.7
STYLE = {  # 1080p 下的数值：字体、中文字号、英文字号、中文底边离画面底、描边、阴影
    "journal": ("LXGW WenKai", 72, 40, 140, 2, 1.5),
    "beat": ("LXGW WenKai", 60, 34, 120, 2, 1.5),
    "essay": ("LXGW WenKai", 76, 42, 140, 2.5, 1.5),
}
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")


def pair(x):
    """字幕可以写成 "中文" 或 ["中文", "English"]"""
    return (x, "") if isinstance(x, str) else (x[0], x[1] if len(x) > 1 else "")


def chars(t):
    """中日文按字数算，英文按每 2.5 个字母折算 1 个字"""
    c = len(CJK.findall(t))
    return c + len(re.sub(r"\W", "", CJK.sub("", t))) / 2.5


def reading_speed(s):
    n = sum(chars(pair(x)[0]) for x in s["subs"])
    return n / s["dur"] if n else 0


def load(path):
    with open(path, encoding="utf-8") as fh:
        p = json.load(fh)
    base = os.path.dirname(os.path.abspath(path))
    fix = lambda f: f if os.path.isabs(f) else os.path.join(base, f)
    p.setdefault("size", [1920, 1080])
    p.setdefault("fps", 30)
    p.setdefault("style", "journal")
    p.setdefault("bgm", [])
    if p["style"] not in STYLE:
        sys.exit(f"style 只能是 {list(STYLE)}")
    if any(v % 2 for v in p["size"]):
        sys.exit("size 必须是偶数")
    p["work"] = fix(p.get("work", "_work"))
    p["fonts"] = fix(p.get("fonts", "fonts"))
    for b in p["bgm"]:
        b["src"] = fix(b["src"])
    beats, k = None, 0
    if p.get("beats"):
        with open(fix(p["beats"]), encoding="utf-8") as fh:
            bj = json.load(fh)
        beats, k = bj["beats"], p.get("beat_start", bj["downbeat_index"])
        p["beat_offset"] = beats[k]
    frame, zero = 0, beats[k] if beats else 0
    for n, s in enumerate(p["shots"], 1):
        if "src" not in s and "card" not in s:
            sys.exit(f"镜头 {n} 既没有 src 也没有 card")
        if "src" in s:
            s["src"] = fix(s["src"])
        s.setdefault("in", 0)
        s.setdefault("speed", 1)
        s.setdefault("subs", [])
        s.setdefault("pop", [])
        if "beats" in s:
            if not beats:
                sys.exit(f"镜头 {n} 用了 beats，但清单里没有拍点文件")
            k += s["beats"]
            if k >= len(beats):
                sys.exit(f"镜头 {n} 超出了歌曲的拍数")
            end = round((beats[k] - zero) * p["fps"])
        elif "dur" in s:
            if beats:
                sys.exit(f"镜头 {n}：用了拍点文件就要写 beats，不要写 dur，否则后面全部错位")
            end = frame + round(s["dur"] * p["fps"])
        else:
            sys.exit(f"镜头 {n} 缺少 dur 或 beats")
        # 用累计帧数取整，误差不会越积越大
        s["start"], s["frames"] = frame / p["fps"], end - frame
        s["dur"] = s["frames"] / p["fps"]
        if s["frames"] < 1:
            sys.exit(f"镜头 {n} 时长为 0")
        frame = end
    p["total"] = frame / p["fps"]
    return p


def segment(p, s):
    """渲染一个镜头，返回缓存路径"""
    W, H = p["size"]
    keys = ("src", "in", "speed", "crop", "rotate", "flip180", "stabilize", "grade", "audio",
            "flash", "frames", "card", "color", "eq", "fit")
    sig = json.dumps([{k: s.get(k) for k in keys}, p["size"], p["fps"], p["style"], MIX,
                      os.path.getmtime(s["src"]) if "src" in s else 0], sort_keys=True)
    out = os.path.join(p["work"], hashlib.sha1(sig.encode()).hexdigest()[:16] + ".mkv")
    if os.path.exists(out):
        return out, False
    tmp = out[:-4] + ".part.mkv"
    enc = ["-frames:v", s["frames"], "-c:v", "libx264", "-preset", "veryfast", "-crf", 15,
           "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "-ar", 48000, "-ac", 2, tmp]
    silence = ["-f", "lavfi", "-t", s["dur"], "-i", "anullsrc=r=48000:cl=stereo"]
    if "card" in s:
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-t", s["dur"] + 1, "-i",
             f"color={s.get('color', 'black')}:s={W}x{H}:r={p['fps']}", *silence, "-map", "0:v", "-map", "1:a", *enc])
        os.replace(tmp, out)
        return out, True

    info = probe(s["src"])
    span = s["dur"] * s["speed"]
    if s["in"] + span > info["dur"] + 0.05:
        sys.exit(f"{os.path.basename(s['src'])} 只有 {info['dur']:.1f}s，用不到 {s['in'] + span:.1f}s。"
                 "请缩短镜头或换素材，不要用定格凑时长")
    cut = ["-ss", s["in"], "-t", span + 0.5, "-i", s["src"]]
    vf = []
    if s.get("flip180"):
        vf.append("hflip,vflip")
    if s.get("stabilize"):
        trf = os.path.join(p["work"], "shake.trf").replace("\\", "/").replace(":", "\\:")
        pre = ",".join(vf + [f"vidstabdetect=shakiness=6:result='{trf}'"])
        run(["ffmpeg", "-v", "error", *cut, "-an", "-vf", pre, "-f", "null", "-"])
        vf.append(f"vidstabtransform=input='{trf}':smoothing={45 if s['stabilize'] == 'strong' else 20}:optzoom=1")
    if s.get("rotate"):  # 正数为顺时针；旋转后放大裁掉黑角
        a = abs(s["rotate"]) * 3.14159 / 180
        z = 1 + a * max(info["w"] / info["h"], info["h"] / info["w"])
        vf.append(f"rotate={s['rotate']}*PI/180,crop=trunc(iw/{z:.4f}/2)*2:trunc(ih/{z:.4f}/2)*2")
    if s.get("crop"):  # 比例 0-1：左, 上, 宽, 高
        x, y, w, h = s["crop"]
        vf.append(f"crop=trunc(iw*{w}/2)*2:trunc(ih*{h}/2)*2:iw*{x}:ih*{y}")
    if s.get("fit") == "window":  # 竖屏素材放黑底中间，不用虚化背景
        vf.append(f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2")
    else:
        vf.append(f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}")
    vf.append(f"setpts=(PTS-STARTPTS)/{s['speed']},fps={p['fps']},setsar=1,format=yuv420p")
    if s.get("eq"):
        vf.append(f"eq={s['eq']}")
    g = s.get("grade") or {"journal": "soft", "beat": "day", "essay": "bright"}[p["style"]]
    if g not in GRADES:
        sys.exit(f"没有这个调色：{g}，可选 {list(GRADES)}")
    graph = "[0:v]" + ",".join(vf)
    if GRADES[g]:
        graph += f",split[a][b];[a]{GRADES[g]},format=yuv420p[c];[c][b]blend=all_mode=normal:all_opacity={MIX}"
    if g == "soft":
        graph += ",noise=alls=6:allf=t"
    if s.get("flash"):
        graph += ",fade=in:0:3:color=white"
    graph += "[v]"
    vol = s.get("audio", 0 if p["style"] in ("beat", "essay") else 0.5)
    if info["audio"] and vol:
        tempo, t = [], s["speed"]
        while t > 2:
            tempo.append("atempo=2")
            t /= 2
        while t < 0.5:
            tempo.append("atempo=0.5")
            t /= 0.5
        tempo.append(f"atempo={t}")
        # 高通去风噪；两端 40ms 淡变避免接缝爆音
        graph += (f";[0:a]{','.join(tempo)},highpass=f=140,volume={vol},apad,atrim=0:{s['dur']},"
                  f"afade=in:d=0.04,afade=out:st={max(s['dur'] - .04, 0)}:d=0.04[a0]")
        run(["ffmpeg", "-v", "error", "-y", *cut, "-filter_complex", graph,
             "-map", "[v]", "-map", "[a0]", *enc])
    else:
        run(["ffmpeg", "-v", "error", "-y", *cut, *silence, "-filter_complex", graph,
             "-map", "[v]", "-map", "1:a", *enc])
    os.replace(tmp, out)
    return out, True


def ts(t, srt=False):
    if srt:
        ms = round(t * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    cs = round(t * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def subtitles(p, path):
    """生成 ASS。中英文分层摆放，两行中文时英文自动下移，不会重叠。"""
    W, H = p["size"]
    k = min(W, H) / 1080
    font, zh, en, base, bord, shad = STYLE[p["style"]]
    f = lambda v: round(v * k, 1)
    mk = lambda name, face, size, color, b=bord, bold=0: (
        f"Style: {name},{face},{f(size)},{color},&H000000FF,&H64201810,&H78000000,{bold},0,0,0,"
        f"100,100,0,0,1,{f(b)},{f(shad)},2,40,40,40,1")
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
             "WrapStyle: 2", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
             "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,"
             "Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,"
             "MarginL,MarginR,MarginV,Encoding",
             mk("Zh", font, zh, "&H00FFFFFF"), mk("En", "Lato", en, "&H00F2F2F2", 1.5),
             mk("Pop", "ZCOOL KuaiLe", 76, "&H0066D8FF", 3), mk("PopEn", "Lato", 40, "&H00FFFFFF", 2),
             mk("StampT", "Lato", 38, "&H00FFFFFF", 1.5), mk("StampP", font, 50, "&H00FFFFFF"),
             mk("Card", "ZCOOL KuaiLe" if p["style"] == "journal" else font,
                150 if p["style"] == "journal" else 76, "&H00FFFFFF", 0),
             mk("CardS", font, 46, "&H00FFFFFF", 0), mk("Shape", "Lato", 20, "&H00C4DEEF", 0),
             "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
    esc = lambda t: t.replace("{", "（").replace("}", "）").replace("\n", "\\N")
    add = lambda a, b, st, tag, text, layer=1: lines.append(
        f"Dialogue: {layer},{ts(a)},{ts(b)},{st},,0,0,0,,{{{tag}}}{esc(text) if st != 'Shape' else text}")
    srt = []
    for s in p["shots"]:
        a, d = s["start"], s["dur"]
        if s.get("transition") in ("page", "tape") and a > 0:
            # 色块横扫过切点：page 奶油色整页，tape 是一条斜胶带；都在中点完全盖住画面
            col = "&HE1F0F7&" if s["transition"] == "page" else "&H9CCBE8&"
            sl, t0, t1 = H * 0.25, max(a - 0.28, 0), a + 0.28
            w = W + 2 * sl
            shape = f"m {sl:.0f} 0 l {w:.0f} 0 l {w - sl:.0f} {H} l 0 {H}"
            c = (W - w) / 2
            add(t0, t1, "Shape", f"\\an7\\1c{col}\\shad0\\p1\\move({-w:.0f},0,{2 * c + w:.0f},0)", shape, 5)
        if "card" in s:
            txt = s["card"]
            y = H / 2 - (f(50) if s.get("card_sub") else 0)
            add(a, a + d, "Card", f"\\an5\\pos({W / 2:.0f},{y:.0f})\\fad(200,150)", txt)
            if s.get("card_sub"):
                add(a, a + d, "CardS", f"\\an5\\pos({W / 2:.0f},{y + f(130):.0f})\\fad(400,150)", s["card_sub"])
        if s.get("stamp"):
            t, place = s["stamp"]
            e = a + min(d, 3.5)
            add(a, e, "StampT", f"\\an7\\pos({f(70)},{f(60)})\\fad(200,200)", t)
            add(a, e, "StampP", f"\\an7\\pos({f(70)},{f(104)})\\fad(200,200)", place)
        texts = [pair(x) for x in s["subs"]]
        tot = sum(chars(z) or 1 for z, _ in texts)
        t = a
        for z, e in texts:
            n = d * (chars(z) or 1) / tot
            y = H - f(base)
            add(t, t + n, "Zh", f"\\an2\\pos({W / 2:.0f},{y:.0f})\\fad(80,80)", z)
            if e:
                add(t, t + n, "En", f"\\an8\\pos({W / 2:.0f},{y + f(8):.0f})\\fad(80,80)", e)
            srt.append((t, t + n, z + ("\n" + e if e else "")))
            t += n
        for i, q in enumerate(s["pop"]):
            z, e = pair(q["text"])
            x, y = q.get("at", [0.5, 0.42])
            t0 = a + q.get("t", 0.2 + i * 0.5)
            t1 = min(t0 + q.get("dur", 99), a + d)
            if t0 >= a + d:
                sys.exit(f"花字「{z}」的出现时间超过了镜头长度")
            r = q.get("angle", 5 if i % 2 == 0 else -4)
            anim = f"\\frz{r}\\fscx80\\fscy80\\t(0,140,\\fscx100\\fscy100)\\fad(100,100)"
            add(t0, t1, "Pop", f"\\an2\\pos({x * W:.0f},{y * H:.0f}){anim}", z, 2)
            if e:
                add(t0, t1, "PopEn", f"\\an8\\org({x * W:.0f},{y * H:.0f})\\pos({x * W:.0f},{y * H + f(4):.0f}){anim}", e, 2)
    with open(path + ".ass", "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(path + ".srt", "w", encoding="utf-8") as fh:
        for i, (a, b, t) in enumerate(srt, 1):
            fh.write(f"{i}\n{ts(a, True)} --> {ts(b, True)}\n{t}\n\n")


def ass_filter(p, path):
    q = lambda x: x.replace("\\", "/").replace(":", "\\:").replace("'", "'\\\\\\''")
    return f"ass='{q(path)}':fontsdir='{q(p['fonts'])}'"


def music(p):
    """返回 BGM 的输入和滤镜。keep_voice 的镜头里 BGM 自动压到约 0.1。"""
    inputs, graph, labels = [], [], []
    for i, b in enumerate(p["bgm"], 1):
        st = b.get("start", 0)
        en = min(b.get("end", p["total"]), p["total"])
        length = en - st
        v = b.get("vol", 1.0 if p["style"] == "beat" else 0.38)
        song_in = b.get("in", p.get("beat_offset", 0) if i == 1 else 0)
        if song_in + length > probe(b["src"])["dur"] + 0.1:
            print(f"注意：{os.path.basename(b['src'])} 不够长，{en:.0f} 秒前会提前没声音")
        expr = str(v)
        for s in p["shots"]:
            if s.get("keep_voice"):
                a, z = s["start"] - st, s["start"] + s["dur"] - st
                expr = f"({expr})*(1-{1 - 0.1 / v if v > 0.1 else 0:.3f}*clip(min((t-{a:.2f})/0.5+1,({z:.2f}-t)/0.5+1),0,1))"
        inputs += ["-ss", song_in, "-t", length, "-i", b["src"]]
        fi, fo = b.get("fade_in", 0.02 if st == 0 else 1.0), b.get("fade_out", 1.5)
        graph.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,volume='{expr}':eval=frame,"
                     f"afade=in:d={fi},afade=out:st={max(length - fo, 0):.3f}:d={fo},"
                     f"adelay={round(st * 1000)}:all=1[m{i}]")
        labels.append(f"[m{i}]")
    graph.append(f"[0:a]{''.join(labels)}amix=inputs={len(labels) + 1}:normalize=0:duration=first[mix]")
    return inputs, ";".join(graph)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("out")
    ap.add_argument("--budget", type=float, default=0)
    ap.add_argument("--stills", action="store_true")
    a = ap.parse_args()
    p = load(a.project)
    os.makedirs(p["work"], exist_ok=True)
    if not os.path.isdir(p["fonts"]):
        print("注意：没有字体文件夹，会用系统字体代替。先跑 get_fonts.py")
    if not a.stills and os.path.exists(a.out):
        sys.exit(f"{a.out} 已存在。换一个版本号，不要覆盖给用户看过的版本")
    t0, segs = time.time(), []
    for n, s in enumerate(p["shots"], 1):
        path, fresh = segment(p, s)
        segs.append(path)
        if fresh:
            print(f"镜头 {n}/{len(p['shots'])}", flush=True)
        if a.budget and time.time() - t0 > a.budget and n < len(p["shots"]):
            sys.exit(f"到时间了，已完成 {n}/{len(p['shots'])}，再跑一次同样的命令继续")
    tag = os.path.join(p["work"], "subs_" + os.path.splitext(os.path.basename(a.out.rstrip("/")))[0])
    subtitles(p, tag)

    if a.stills:
        os.makedirs(a.out, exist_ok=True)
        for n, (s, seg) in enumerate(zip(p["shots"], segs), 1):
            t = s["dur"] * 0.6
            run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", seg, "-frames:v", 1, "-vf",
                 f"setpts=PTS-STARTPTS+{s['start'] + t:.3f}/TB,{ass_filter(p, tag + '.ass')}",
                 "-q:v", 3, os.path.join(a.out, f"still_{n:03d}.jpg")])
        print(f"{len(segs)} 张定格 → {a.out}")
        return

    lst = tag + ".txt"
    with open(lst, "w", encoding="utf-8") as fh:
        fh.writelines("file '{}'\n".format(os.path.abspath(s).replace("'", "'\\''")) for s in segs)
    src = ["-f", "concat", "-safe", 0, "-i", lst]
    ins, graph = music(p)
    target = "loudnorm=I=-14:TP=-1.5:LRA=11"
    err = run(["ffmpeg", "-hide_banner", *src, *ins, "-filter_complex",
               graph + f";[mix]{target}:print_format=json[o]", "-map", "[o]", "-f", "null", "-"]).stderr
    m = json.loads(err[err.rindex("{"):err.rindex("}") + 1])
    if m["input_i"] == "-inf":
        norm = "anull"
        print("注意：全片没有声音")
    else:
        norm = (f"{target}:linear=true:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
                f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}")
    root = os.path.splitext(a.out)[0]
    tmp = root + ".part.mp4"
    run(["ffmpeg", "-v", "error", "-y", *src, *ins, "-filter_complex",
         f"[0:v]{ass_filter(p, tag + '.ass')},format=yuv420p[v];{graph};[mix]{norm},aresample=48000[o]",
         "-map", "[v]", "-map", "[o]", "-c:v", "libx264", "-preset", "medium", "-crf", 20,
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", p["total"], tmp])
    os.replace(tmp, a.out)
    os.replace(tag + ".srt", root + ".srt")
    run(["ffmpeg", "-v", "error", "-y", "-i", a.out, "-vf", "scale=-2:540", "-crf", 31, "-c:v", "libx264",
         "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", root + "_预览540p.mp4"])
    with open(root + "_清单.txt", "w", encoding="utf-8") as fh:
        fh.write(f"{os.path.basename(root)}  成片 {p['total']:.1f} 秒\n")
        for n, s in enumerate(p["shots"], 1):
            fh.write(f"{n:03d}  {ts(s['start'])}  {os.path.basename(s.get('src', '文字卡'))}  入点 {s['in']}  "
                     f"{s['dur']:.2f}s  x{s['speed']} | {' / '.join(pair(x)[0] for x in s['subs']).replace(chr(10), ' ')} | "
                     f"{' / '.join(pair(q['text'])[0] for q in s['pop'])}\n")
    print(f"完成：{a.out}，{p['total']:.1f} 秒")


if __name__ == "__main__":
    main()
