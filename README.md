# vlog-jianji-skill

不会剪辑，也能让 AI 把手机素材剪成 vlog。

这是一个给 AI 工具用的剪辑 skill，采用开放的 [Agent Skills](https://agentskills.io) 格式。装好以后对 AI 说“帮我把这些素材剪成 vlog”，它会先问你要什么风格，再一步步盘点素材、列大纲、配字幕、调色、卡点、给路人打码、做封面。规则来自几期真实 vlog 反复修改后的经验。

## 三种风格

| 风格 | 适合 | 你要准备 |
|---|---|---|
| 手账杂志 | 旅行、出游 | 2–3 首歌 |
| 卡点MV | 15–60 秒的城市碎片 | 一首节奏清楚的歌 |
| 叙事散文 | 有一篇自己写好的长文 | 原文、1–2 首歌 |

## 谁做什么

- **你**：拍素材、选歌、写文案、在几个方案里做决定、最后把关。
- **AI**：看完所有素材、列大纲、剪辑、字幕和翻译、调色、打码、自检、封面、标题备选。

## 安装

先点这里下载：[`vlog-jianji-skill.zip`](https://github.com/ongoingseasons/vlog-jianji-skill/releases/latest/download/vlog-jianji-skill.zip)。所有版本在 [Releases](https://github.com/ongoingseasons/vlog-jianji-skill/releases) 页，点开文件列表里的同名 ZIP 也能下载。不要用绿色的 Code 按钮，也不要下 Source code，那是整个仓库，直接传上去装不了。

你的 AI 工具要能看图，还要能在电脑或云端运行命令。这套流程目前只在 Claude 上用过，其他支持 skill 的工具理论上也能用，没有测试。

**Claude**
1. 在 Settings → Capabilities 打开代码执行（Code execution and file creation）。
2. 打开 Plugins → Add → Upload plugin，上传这个 ZIP，不用解压。界面里如果还是 Customize，就走 Customize → Skills → + → Create skill → Upload a skill。

**Claude Code**：解压后把 `vlog-jianji-skill` 文件夹放进 `~/.claude/skills/`。

**Codex**：解压后把 `vlog-jianji-skill` 文件夹放进 `~/.agents/skills/`。

**其他工具**：按它自己的 skill 安装说明放。不支持 skill 的，可以让它先读 `SKILL.md` 再照着做，效果没那么稳。

**素材多的话，请用能直接读写你电脑文件夹的桌面版或命令行工具**。网页版要一个个上传素材，只适合试几段短的。

电脑上需要有 [ffmpeg](https://ffmpeg.org/download.html) 和 Python 3.9+，没有的话让 AI 帮你装。

## 开始用

> 帮我把「周末去海边」这个文件夹里的素材剪成 vlog，手账风，歌在音乐文件夹里。

第一次会问你几个问题（能不能露脸、要不要双语字幕、发在哪个平台），答案存在你自己的文件夹里，以后不再问。

## 要知道的限制

- 需要有 AI 工具的账号，剪一期会用掉不少额度，长片可能要分几次。
- AI 听不到声音。拍点和混音靠信号分析，成片要你自己听一遍。
- 路人打码会漏，发布前请自己再看一遍。
- 第一版通常不是终版，改几轮很正常。
- 拼贴开头、小窗动画这类效果没有现成脚本，由 AI 按说明现做，效果会有出入。
- 不包含任何歌曲、样片和字体。字体由脚本从官方来源下载，均为 SIL OFL 许可；人脸检测模型来自 OpenCV Zoo（MIT）。歌曲版权请自行确认。

## 文件

- `vlog-jianji-skill/SKILL.md`：流程和规则
- `vlog-jianji-skill/references/`：三种风格、检查清单、剪辑清单格式
- `vlog-jianji-skill/scripts/`：盘点、找拍点、查镜头、渲染、打码、封面、下载字体

个人项目，与上面提到的 AI 公司无关。MIT 许可。
