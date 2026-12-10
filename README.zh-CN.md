<p align="left"><img src="assets/thinkdust-mark.svg" width="44" alt="ThinkDust"></p>

# Sift 筛片

**拍完几分钟，就知道哪些素材能用。** Sift 会拿一份问题清单，逐条判断文件夹里的每一段视频，比如“有没有失焦”“能不能看清车牌”“这是什么镜头”，再把答案和每个答案的把握程度写进表格。模型把握不大的，会放进复核队列，由人来确认。

由 [ThinkDust AI](https://thinkdustai.com) 开发，免费开源（MIT 许可）。官网与下载：**[thinkdustai.com/sift](https://thinkdustai.com/sift/)**

[English](README.md)

一句话找镜头：输入「在雪山散步的镜头」，不用先筛片也能搜整个文件夹。

![用一句话找镜头](docs/screenshots/sift-search.webp)

筛完的素材按标签、人声、空镜、废片分好，点开就能看每个判断和语音转写。

![筛完的素材库](docs/screenshots/sift-library.webp)

<sub>截图里的画面是示意素材。</sub>

## 为什么快

Sift 用的是 **Gemini Decisions**（`gemini-decision-1`）。这个模型不写描述，而是对一组选项一次性打分，直接返回概率，所以不用等它生成文字，也不用再从文字里提取标签。一个模板里的所有问题，一次请求就能全部回答。每条素材只发送 1 帧每秒、360p 的低清代理，原片不会离开你的电脑。

## 场景模板

| 模板 | 判断什么 |
| --- | --- |
| 拍摄现场筛片 | 废片、失焦、曝光、抖动、话筒或器材入画、路人看镜头、开头结尾没留余量、收音问题 |
| 发布前隐私体检 | 人脸、儿童、车牌、门牌地址、快递单、屏幕上的私人信息、证件和银行卡、工牌校服、说出口的个人信息。每 10 秒判断一次，标出时间段 |
| 数字人视频质检 | 适配 HeyGen、D-ID、Synthesia 等：口型、面部瑕疵、机械音、读错词、眼神、抠像、字幕，以及和脚本是否一致 |
| AI 生成视频质检 | 是否符合提示词、手部畸形、面部扭曲、文字乱码、物体凭空出现或消失、动作不自然、人物外貌前后不一致、水印、闪烁 |
| 通用素材整理 | 废片、收音、语言、场景、镜头用途，加 1–5 分可用度 |
| 生活与旅行 vlog | 对镜头讲话、日常跟拍、风景空镜、食物细节、自拍视角 |
| 人物访谈 | 回答、提问、反应镜头、环境交代，以及眼神和收音问题 |
| 活动与演出 | 舞台、观众、展位、交流区，以及高光时刻 |
| 婚礼跟拍 | 准备、仪式、誓言与戒指、致辞、宴席、新人合影、宾客、布置细节 |
| 产品与教程 | 口播介绍、操作演示、使用场景、材质特写、产品是否清晰、反光指纹 |
| 录屏素材 | 什么类型的软件、有没有误入画面的私人窗口、空白卡顿段。每 20 秒判断一次 |
| 口播与带货 | 是否看镜头、是否念稿、口误卡壳、有没有说价格、有没有行动号召、产品是否出镜 |
| 校园与教育活动 | 校园、图书馆、实验室、教室、教育展、城市街景，学校和活动从文件夹名识别 |

每个模板都是 `profiles/` 里的一个 YAML 文件。想改的话，在界面里点「复制成我的模板」，或者把文件复制到 `~/.thinkdust-sift/profiles/` 再改。`id` 相同的文件会替换内置模板。

## 开始使用

**直接用程序（不用装 Python，也不用命令行）**：在 Releases 下载 `Sift-Windows.zip`，解压后双击 `Sift`。FFmpeg 已经打包在里面。在「更多设置」里填 Gemini API Key，点「记住」。想在 Windows 上自己打包，双击 `build_windows.cmd`，会生成 `dist\Sift` 文件夹和桌面快捷方式。

**Mac**：下载 `Sift-macOS-AppleSilicon.zip`（M1 到 M4 芯片）或 `Sift-macOS-Intel.zip`（Intel 芯片），解压后把 `Sift.app` 拖进“应用程序”。两个版本都可在 GitHub Actions 的 Build Sift for macOS 工作流中构建。接收方需在 Mac 上安装 FFmpeg，例如用 Homebrew。程序没有签名，第一次打开时右键选「打开」，或者到「系统设置 > 隐私与安全性」里点「仍要打开」。Sift 不会在程序坞显示图标，打开后直接在浏览器里使用。给 Agent 用的程序在 `Sift.app/Contents/MacOS/sift-cli`，参数是 `--mcp`。

**从源码运行：**


需要 Python 3.11 或更新版本、[FFmpeg](https://ffmpeg.org/download.html)，以及在 [Google AI Studio](https://aistudio.google.com/apikey) 申请的 Gemini API Key。Gemini Developer API 有免费额度，具体限额以 AI Studio 里你项目的 rate limit 页面为准。

1. 下载或 clone 这个仓库。
2. Windows 双击 `start_windows.cmd`；macOS 双击 `start_mac.command`（第一次需要右键选“打开”）。第一次运行会自动建好 `.venv` 环境。
3. 浏览器里会打开工作台。在「更多设置」里填 API Key，或者把 `.env.example` 复制成 `.env`，填上 `GEMINI_API_KEY`。
4. 选场景，选素材文件夹，先点「试跑 10 条」。

安装 FFmpeg：Windows 运行 `winget install ffmpeg`，macOS 运行 `brew install ffmpeg`。装好了还提示找不到，就在「更多设置」里指定 FFmpeg 所在的文件夹。

## 三档分析

| 档位 | 做什么 | 什么时候用 |
| --- | --- | --- |
| 轻度 | 只问模板里最关键的几道题，用 0.5 帧每秒、240p 的代理 | 整张卡、整块盘先过一遍 |
| 标准 | 问完整个模板 | 大多数时候 |
| 深度 | 每 15 秒判断一次，标出可用区间和精华段，给同一段的多条 take 分组并标出最好的一条；装了 Whisper 会转写 | 访谈、口播，以及所有要拿来剪的素材 |

模板里每道题都写了从哪一档开始问（`depth: lite`、`standard` 或 `deep`）。

## 对照脚本和提示词（适配 HeyGen 等 AI 视频工具）

在视频旁边放一个同名文本文件，比如 `intro.mp4` 配 `intro.script.txt`，或者 `shot_03.mp4` 配 `shot_03.prompt.txt`。模板里设置了 `context: true` 的（数字人质检、AI 生成视频质检、口播与带货），会把这段文字和视频一起交给模型，判断数字人说的是不是脚本里的内容，生成的画面有没有按提示词来。

## 结果怎么用

- **素材库**：缩略图，按待复核、需要注意、精华、有人声、空镜、废片筛选，可以搜文件名、标签和台词，页面里直接播放。分段模板点时间段就跳到对应秒数。
- **复核队列**：只看把握不大的答案。按 1–9 选答案，回车确认并进入下一条，→ 跳过。修改会写回表格。
- **导出**：把当前筛选出的素材复制到另一个文件夹（只复制，不移动原片），或者另存为一份新表格。
- **送进剪辑软件**：把当前筛选结果导出成 DaVinci Resolve 的元数据 CSV（文件 > 导入元数据到 > 媒体池），或者 Premiere Pro 的 XML 素材箱，每条素材都带着可用区间、精华段和需要注意的时间点作为标记。命令行也可以：`python export_nle.py <表格.csv> --format resolve|premiere`。
- **登记处理情况**：给素材打分、设状态（待剪、已选用、已用于成片、不用、已打码）、写用在哪个成片、加备注，都会存进表格。
- **续跑**：用同一个表格再跑一次，做过的素材会自动跳过。随时停止都不会丢结果。

## 命令行

```bash
python sift.py --list-profiles
python sift.py --input-dir "/Volumes/Card/DCIM" --profile shoot-check --dry-run
python sift.py --input-dir "D:\素材" --profile privacy --concurrency 2
```

`--dry-run` 最多处理 10 条新素材。不指定 `--output-csv` 时，表格放在素材文件夹里，文件名是 `sift-<模板>.csv`。

本地语音转写是可选的：先 `pip install -r requirements-whisper.txt`，再打开「语音转写」（或加 `--whisper`）。转写在你自己的电脑上进行，只处理收音被判断为有人声的片段。

轻度和不需要时间分段的标准任务会检查至少 20 秒的素材。片头、中段、片尾的关键帧足够密时，Sift 只解码关键帧并保留音轨。代理生成失败或时长不足时，会回到常规转码。关键帧之间短暂出现的画面可能漏掉。深度和需要时间分段的标准任务使用常规解码，并让生成的代理更容易按时间定位。

对至少 15 分钟且无需时间分段的素材，轻度每 30 秒取一帧，标准每 15 秒取一帧。音轨保留全程。画面采样变稀可以减少代理画面和模型输入，源文件的读取与解码耗时仍取决于文件和关键帧分布。

Gemini Decision 1 免费层的公开额度是每分钟 50,000 tokens、每分钟 200 个请求、每天 10,000 个请求。Sift 在单次运行内按估算值控制在每分钟 45,000 tokens 和 180 个请求以内。实际项目额度和其他程序的使用量以 Google AI Studio 为准。超过 4 分钟的素材避免提交一整段高密度音画。对启用稀疏画面采样的长片，云端收音判断每个分析区间只听片头、中段、片尾各约 20 秒。开启标准档本地转写时，完整台词写进 CSV，云端画面判断可参考有长度限制的台词摘录。运行结束时会汇总 Gemini 响应实际报告的输入 tokens。[Google 免费层配额](https://aistudio.google.com/docs/rate-limits#gemini-decision)

## 表格说明

每条素材一行，列分四组：

- **身份**：`file_path` 完整路径、`file_name` 文件名、`rel_path` 相对路径、`card` 卡或批次（第一层文件夹）、`fingerprint` 文件指纹（大小加首尾各 1MB，换盘符、挪文件夹也认得出是同一条）、`duplicate_of` 重复于哪一条。
- **拍摄和文件**：`shoot_date` 日期、`shoot_time` 时间、`duration_sec` 时长、`orientation` 横竖屏、`resolution` 分辨率、`fps` 帧率、`video_codec` 编码、`bitrate_mbps` 码率、`color` 色彩（SDR、HDR HLG、HDR PQ）、`camera` 机型、`timecode` 时间码、`audio_channels` 声道、`gps` 位置、`file_size_mb` 大小、`context_file` 对照的脚本文件，以及模板定义的文件夹标签。
- **答案**：每道题有答案和把握程度（`_conf`）；是否题还有概率（`_p`），需要注意的题还有时间段（`_times`）。`usable_ranges` 可用区间和 `highlight_ranges` 精华段来自深度分析。
- **流转和溯源**：`take_group` take 组、`best_take` 是否最佳、`flags` 需要注意、`needs_review` 待复核、`reviewed` 已复核、`rating` 人工评分、`status` 状态、`used_in` 用在哪、`notes` 备注、`transcript` 转写、`model` 模型、`template_version` 模板版本、`analyzed_at` 分析时间。

旧版本生成的表格，下次运行时会自动升级成新的列。文件是带 BOM 的 UTF-8，Excel 直接打开不会乱码。

## 写自己的模板

```yaml
id: my-check
name: {zh: 我的检查, en: My check}
description: {zh: ..., en: ...}
timeline_seconds: 0        # 大于 0 时每 N 秒判断一次，并记录时间段
review_below: 0.6          # 把握低于这个值，进入复核队列
questions:
  - id: logo
    type: yes_no           # yes_no 是否题 / choice 单选 / score 打分
    label: {zh: 客户 logo, en: Client logo}
    ask: {zh: 画面里能看到客户的 logo 吗？, en: Is the client's logo visible?}
    flag: true             # 回答“是”算作需要注意
    threshold: 0.5
  - id: shot
    type: choice
    scope: visual          # all 音画一起 / audio 只听 / visual 只看
    label: {zh: 景别, en: Framing}
    ask: {zh: 这个镜头是什么景别？, en: How is this shot framed?}
    options:
      wide: {zh: 远景, en: Wide, tags: [establishing]}
      close: {zh: 特写, en: Close-up}
```

界面能识别的选项标签：`speech` 有人声、`silent` 无音轨时使用、`junk` 废片、`establishing` 空镜、`flag` 需要注意，以及转写语言 `lang_zh` / `lang_en` / `lang_mixed`。

## 隐私

Sift 会把低清代理发给 Google 的 Gemini API。按照 Google 的条款，免费档提交的内容可能被用于改进 Google 的产品。客户素材、学生肖像，或者当事人没有同意的内容，建议使用付费档。Sift 只是帮你初筛，不能保证结果完全干净：隐私模板宁可多报，发布前仍然要有人看一遍。

## 在 Codex、Antigravity、WorkBuddy、Claude 里用

在程序里点「接入 Agent」，在 Codex、Antigravity、WorkBuddy 或 Claude Desktop 旁边点「一键接入」，Sift 会写好对应的配置文件（原文件先备份成 .bak），重启那个应用即可；Claude Code 提供可以直接复制的命令。背后是 `sift-cli --mcp`（源码用 `python app.py --mcp`）这个 MCP 服务，有四个工具：列出模板、筛选文件夹、查询表格、导出给剪辑软件。各个 Agent 的配置方法见 [docs/agents.md](docs/agents.md)，给 Agent 看的说明在 [AGENTS.md](AGENTS.md)。也可以把整个文件夹放进 skills 目录，让 `SKILL.md` 位于根目录。

---

Sift · [ThinkDust AI](https://thinkdustai.com) · MIT 许可

### 模式速度和拍摄位置

轻度、无需时间轴的标准模式可从匹配的 DJI LRF 生成代理。隐私体检等时间轴模板会从原片生成代理，再分段请求判断。标准隐私体检的目标分段长度为 10 秒，长素材可能要等每分钟请求预算恢复。运行记录分别提示本地预算等待和服务端重试，完成后显示整批耗时。

素材卡片和 CSV 显示原片所在文件夹。原片包含支持的定位标签时，CSV 会保存坐标（`gps`）和设备记录的地名（`location_name`）；缺少相应标签就留空。读取过程在本地完成。
