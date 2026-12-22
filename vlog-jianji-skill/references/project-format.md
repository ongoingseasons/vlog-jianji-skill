# 剪辑清单 project.json

相对路径都从 project.json 所在的文件夹算起。

```json
{
  "style": "journal",
  "size": [1920, 1080],
  "fps": 30,
  "fonts": "fonts",
  "shots": [
    {"card": "Day1", "card_sub": "坐车去海边", "color": "0x7A4B3A", "dur": 2},
    {"src": "素材/A012.mp4", "in": 3.2, "dur": 4,
     "transition": "page", "stamp": ["2:45 PM", "海边车站"],
     "subs": [["终于到了", "Finally here"]],
     "pop": [{"text": ["票价 200", "200 each"], "at": [0.65, 0.4], "t": 1}]},
    {"src": "素材/A015.mp4", "in": 0.5, "dur": 5, "keep_voice": true, "audio": 1}
  ],
  "bgm": [{"src": "音乐/a.mp3", "vol": 0.38}]
}
```

竖屏成片把 `size` 写成 `[1080, 1920]`。

## 镜头

| 字段 | 说明 |
|---|---|
| `src` / `card` | 素材路径，或者一张文字卡，二选一 |
| `in` | 从素材第几秒开始 |
| `dur` | 在成片里占几秒 |
| `beats` | 卡点风格用它代替 `dur`：占几拍 |
| `speed` | 倍速，默认 1。2 秒的 2 倍速镜头会用掉 4 秒素材 |
| `crop` | `[左, 上, 宽, 高]`，都是 0–1 的比例 |
| `rotate` | 顺时针转几度，可为负，自动裁掉黑角 |
| `flip180` | 画面上下颠倒时写 `true` |
| `stabilize` | `true` 或 `"strong"` |
| `fit` | `"window"`：完整放进黑底中间；默认裁满画面 |
| `grade` | `soft` `bright` `day` `neon` `indoor` `night` `warmbar` `none`，不写用风格默认 |
| `eq` | 额外微调，ffmpeg eq 语法 |
| `flash` | 开头闪白 3 帧 |
| `audio` | 原声音量。journal 默认 0.5，beat 和 essay 默认 0 |
| `keep_voice` | 这个镜头里 BGM 压到约 0.1；要写上 `audio` |
| `transition` | `"page"` 或 `"tape"`，放在后一个镜头上 |
| `stamp` | `["时间", "地点"]` |
| `subs` | 字幕列表，按字数分配时间。每条是 `"中文"` 或 `["中文", "English"]`，`\n` 折行 |
| `pop` | 花字列表：`text`、`at`（0–1 位置）、`t`（第几秒出现）、`dur`、`angle` |
| `card_sub` / `color` | 文字卡的小字和底色 |
| `reuse` | 有意重复使用同一段画面时写 `true` |

## 配乐

`bgm` 每首：`src`、`in`（从歌的第几秒开始）、`start` / `end`（在成片里的位置）、`vol`、`fade_in`、`fade_out`。
歌不够长时脚本会提示，请找旋律相近的位置接一段，并请用户听接缝。

## 卡点

```json
{"style": "beat", "beats": "beats.json",
 "shots": [{"src": "a.mp4", "in": 2, "beats": 1}, {"src": "b.mp4", "in": 0, "beats": 2, "flash": true}],
 "bgm": [{"src": "song.mp3"}]}
```

第一首歌会自动从 `beat_start` 那一拍进，不写时用检测到的小节第一拍。`beat_start` 是 beats.json 里拍点的序号，从 0 开始。
