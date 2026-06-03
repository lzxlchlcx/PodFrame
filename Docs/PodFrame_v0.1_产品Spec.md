# PodFrame v0.1 产品 Spec

## 1. 版本定位

PodFrame v0.1 是一个本地 CLI Demo，用于验证从 B 站长视频生成视觉化内容看板的核心数据管线。

v0.1 不做完整产品形态，不做 Chrome 插件，不做 Web 服务，不做用户系统，也不做 ASR 兜底。它只支持已经带有 B 站官方字幕的视频。

## 2. 一句话定义

输入一个带官方字幕的 B 站视频链接，PodFrame v0.1 自动生成一份包含视频信息、字幕、片段摘要、关键帧和 AI 绘图 prompt 的结构化 JSON，并渲染成本地 HTML 看板。

## 3. 目标用户

v0.1 面向产品验证和内部 Demo，不面向普通终端用户。

主要使用者是：

- 产品设计者：验证“长视频转图文看板”的体验是否成立。
- 开发者：验证 B 站字幕、视频下载、抽帧和 LLM 生成链路是否能跑通。
- 内容创作者：初步判断生成结果是否具备浏览、回看、二次传播价值。

## 4. 核心目标

v0.1 的目标是跑通一条最小可用的数据管线：

```text
B 站视频 URL
  → 视频元信息
  → 官方字幕
  → 时间片段
  → 关键视频帧
  → 片段标题 / 摘要 / 关键词 / 绘图 prompt
  → result.json
  → index.html
```

成功标准：

- 能通过 CLI 输入一个 B 站视频链接。
- 能识别并处理有官方字幕的视频。
- 能输出标准化字幕列表。
- 能生成 8 到 20 个可浏览片段。
- 每个片段包含时间戳、摘要、关键词、关键帧和绘图 prompt。
- 能生成本地 `result.json`。
- 能生成本地可打开的 `index.html` 看板。
- 看板中的片段能跳转回 B 站原视频对应时间点。

## 5. 非目标

v0.1 明确不做：

- 不支持无官方字幕的视频。
- 不接入 ASR。
- 不使用 faster-whisper。
- 不调用 Whisper API。
- 不真正生成 AI 图片。
- 不做 Chrome 插件。
- 不做网页应用服务。
- 不做用户登录。
- 不做数据库。
- 不做任务队列。
- 不做云端部署。
- 不做多用户历史记录。
- 不做小红书、微博、公众号等多平台导出。
- 不做复杂语义分段。
- 不做最佳帧识别。

## 6. 用户流程

### 6.1 正常流程

用户在命令行输入：

```bash
python app.py "https://www.bilibili.com/video/BV1YR5E6EE9o"
```

程序执行：

1. 解析 B 站 URL。
2. 获取视频基础信息。
3. 获取官方字幕。
4. 将字幕清洗为统一格式。
5. 按固定时间窗口切分片段。
6. 下载视频文件。
7. 为每个片段抽取一张关键帧。
8. 调用 LLM 为每个片段生成标题、摘要、关键词和绘图 prompt。
9. 输出 `result.json`。
10. 渲染 `index.html`。
11. 在命令行打印输出路径。

### 6.2 无官方字幕流程

如果视频没有官方字幕，程序直接失败，并提示：

```text
This video has no official subtitles. PodFrame v0.1 only supports Bilibili videos with official subtitles.
```

v0.1 不进入音频下载或 ASR 逻辑。

## 7. 输出目录

每个视频生成独立输出目录：

```text
data/outputs/{bvid}/
  result.json
  index.html
  frames/
    seg_001_120s.jpg
    seg_002_240s.jpg
  raw/
    metadata.json
    subtitle.json
```

说明：

- `result.json` 是核心结构化产物。
- `index.html` 是本地可视化看板。
- `frames/` 存储每个片段对应的视频原始帧。
- `raw/metadata.json` 存储视频元信息原始结果。
- `raw/subtitle.json` 存储官方字幕原始结果，方便调试。

## 8. 核心数据结构

### 8.1 Result

```json
{
  "video": {},
  "transcript": [],
  "segments": []
}
```

### 8.2 Video

```json
{
  "url": "https://www.bilibili.com/video/BV1YR5E6EE9o",
  "bvid": "BV1YR5E6EE9o",
  "aid": 123456,
  "cid": 123456789,
  "title": "对姚顺宇的4小时访谈：请允许我小疯一下！在Anthropic和Gemini训模型、技术预测、英雄主义已过去",
  "duration": 13680,
  "cover": "https://...",
  "source": "bilibili"
}
```

字段说明：

- `url`：原始输入链接。
- `bvid`：B 站 BV 号。
- `aid`：B 站 aid。
- `cid`：B 站 cid，用于获取字幕和视频资源。
- `title`：视频标题。
- `duration`：视频时长，单位秒。
- `cover`：视频封面 URL。
- `source`：固定为 `bilibili`。

### 8.3 TranscriptItem

```json
{
  "start": 12.4,
  "end": 18.7,
  "text": "我是姚顺宇，之前在 Anthropic 做过后训练，后来去了 Google DeepMind。"
}
```

字段说明：

- `start`：字幕开始时间，单位秒。
- `end`：字幕结束时间，单位秒。
- `text`：字幕文本。

### 8.4 Segment

```json
{
  "id": "seg_001",
  "start": 120.0,
  "end": 210.0,
  "title": "竞争与逃逸",
  "summary": "姚顺宇讲述了从清华到硅谷的经历，以及在 AI 研究竞争中的选择与逃避。",
  "keywords": ["竞争", "逃逸", "清华", "硅谷", "AI 研究"],
  "transcript": "该片段内合并后的字幕文本。",
  "frame": "frames/seg_001_120s.jpg",
  "image_prompt": {},
  "bilibili_jump_url": "https://www.bilibili.com/video/BV1YR5E6EE9o?t=120"
}
```

字段说明：

- `id`：片段 ID，格式为 `seg_001`。
- `start`：片段开始时间，单位秒。
- `end`：片段结束时间，单位秒。
- `title`：LLM 生成的片段标题。
- `summary`：LLM 生成的片段摘要。
- `keywords`：LLM 生成的关键词。
- `transcript`：该片段包含的字幕文本。
- `frame`：相对 `index.html` 的关键帧路径。
- `image_prompt`：绘图 prompt 结构。
- `bilibili_jump_url`：跳转原视频对应时间点的链接。

### 8.5 ImagePrompt

```json
{
  "visual_type": "editorial illustration",
  "main_subject": "AI researcher at a crossroads between two paths",
  "scene": "a young researcher standing at a fork in the road, one path leading to a glowing Anthropic logo, the other to a Google DeepMind building, with neural network patterns in the sky",
  "style": "clean tech magazine illustration, soft lighting, modern composition",
  "mood": "thoughtful, contemplative, slightly dramatic",
  "avoid": "text, logos, clutter, distorted hands",
  "prompt": "A clean editorial illustration about an AI researcher choosing between Anthropic and Google DeepMind..."
}
```

字段说明：

- `visual_type`：图像类型。
- `main_subject`：主要视觉主体。
- `scene`：画面场景。
- `style`：视觉风格。
- `mood`：情绪和气质。
- `avoid`：生成时应避免的元素。
- `prompt`：可直接交给图像模型的英文 prompt。

## 9. 模块规格

### 9.1 CLI 入口模块

建议文件：`app.py`

职责：

- 接收 B 站视频 URL。
- 解析可选参数。
- 调用主 pipeline。
- 打印运行结果和输出路径。

输入：

```text
python app.py <bilibili_url>
```

可选参数：

```text
--output-dir data/outputs
--segment-seconds 90
--llm-provider openai
```

v0.1 必需功能：

- 校验用户是否传入 URL。
- 调用 `pipeline.run(url)`。
- 在成功后输出 `result.json` 和 `index.html` 路径。
- 在失败时输出清晰错误信息。

不做：

- 不做交互式命令行。
- 不做多视频批处理。
- 不做后台任务。

### 9.2 Pipeline 编排模块

建议文件：`podframe/pipeline.py`

职责：

- 串联完整处理流程。
- 保持流程清晰，不承载具体实现细节。

核心流程：

```text
resolve_video
  → fetch_official_subtitle
  → split_transcript
  → download_video
  → extract_frames
  → generate_segment_content
  → write_result_json
  → render_html
```

v0.1 必需功能：

- 接收 URL 和配置。
- 创建输出目录。
- 调用各模块完成处理。
- 返回最终 `Result`。

不做：

- 不做重试框架。
- 不做任务状态持久化。
- 不做异步并发编排。

### 9.3 Schema 模块

建议文件：`podframe/schema.py`

职责：

- 定义 v0.1 的核心数据结构。
- 保证 JSON 输出字段稳定。

建议模型：

- `Video`
- `TranscriptItem`
- `ImagePrompt`
- `Segment`
- `Result`

v0.1 必需功能：

- 支持序列化为 JSON。
- 支持从内部 Python 对象生成标准输出。
- 字段命名与产品 spec 保持一致。

不做：

- 不做数据库 ORM。
- 不做复杂版本迁移。

### 9.4 B 站视频解析模块

建议文件：`podframe/bilibili.py`

职责：

- 解析 B 站 URL。
- 获取视频基础信息。
- 获取用于字幕和视频资源请求的 `bvid`、`aid`、`cid`。

输入：

```text
B 站视频 URL
```

输出：

```text
Video
```

v0.1 必需功能：

- 支持标准 B 站视频链接。
- 提取 `bvid`。
- 获取 `title`、`duration`、`cover`、`aid`、`cid`。
- 保存原始 metadata 到 `raw/metadata.json`。

不做：

- 不支持合集复杂分 P 选择。
- 不支持番剧、课程、直播回放等非标准视频形态。
- 不处理登录态依赖内容。

### 9.5 官方字幕模块

建议文件：`podframe/subtitle.py`

职责：

- 获取 B 站官方字幕。
- 将字幕转换成统一的 `TranscriptItem` 列表。

输入：

```text
Video
```

输出：

```text
list[TranscriptItem]
```

v0.1 必需功能：

- 查询视频是否存在官方字幕。
- 下载官方字幕内容。
- 清洗字幕文本。
- 转换为统一结构：`start/end/text`。
- 保存原始字幕到 `raw/subtitle.json`。
- 如果无官方字幕，抛出明确错误。

不做：

- 不做 ASR。
- 不做机器翻译。
- 不做多语言字幕选择策略。
- 不做字幕纠错。

### 9.6 视频下载模块

建议文件：`podframe/downloader.py`

职责：

- 下载用于抽帧的视频文件。

输入：

```text
Video
```

输出：

```text
data/videos/{bvid}.mp4
```

v0.1 必需功能：

- 使用 `yt-dlp` 下载视频。
- 将视频保存到本地固定路径。
- 返回本地视频路径。

不做：

- 不下载音频。
- 不做转码优化。
- 不做清晰度复杂选择。
- 不做缓存淘汰。

### 9.7 片段切分模块

建议文件：`podframe/segmenter.py`

职责：

- 将字幕切分为适合看板展示的片段。

输入：

```text
list[TranscriptItem]
```

输出：

```text
list[Segment]
```

v0.1 必需功能：

- 按固定时间窗口切分，默认每 90 秒一个片段。
- 每个片段聚合窗口内字幕文本。
- 生成片段 ID：`seg_001`、`seg_002`。
- 生成片段 `start` 和 `end`。
- 生成 B 站跳转链接。

不做：

- 不做复杂语义分段。
- 不做话题边界识别。
- 不做 LLM 合并或拆分片段。

### 9.8 关键帧抽取模块

建议文件：`podframe/frame_extractor.py`

职责：

- 为每个片段抽取一张视频原始帧。

输入：

```text
video_path
list[Segment]
```

输出：

```text
frames/*.jpg
```

v0.1 必需功能：

- 使用 `ffmpeg` 抽帧。
- 默认抽帧时间为：

```text
frame_time = segment.start + min(5, segment.duration * 0.2)
```

- 图片命名格式：

```text
seg_001_120s.jpg
```

- 将相对路径写入 `segment.frame`。

不做：

- 不做黑屏检测。
- 不做转场检测。
- 不做多帧候选。
- 不做视觉模型打分。

### 9.9 LLM 内容生成模块

建议文件：`podframe/prompt_generator.py`

职责：

- 基于片段字幕生成展示内容和绘图 prompt。

输入：

```text
Video
list[Segment]
```

输出：

```text
补全 title / summary / keywords / image_prompt 的 list[Segment]
```

v0.1 必需功能：

- 为每个片段生成中文标题。
- 为每个片段生成中文摘要。
- 为每个片段生成 3 到 6 个关键词。
- 为每个片段生成结构化 `ImagePrompt`。
- 要求 LLM 返回可解析 JSON。

输出要求：

```json
{
  "title": "片段标题",
  "summary": "片段摘要",
  "keywords": ["关键词1", "关键词2"],
  "image_prompt": {
    "visual_type": "editorial illustration",
    "main_subject": "...",
    "scene": "...",
    "style": "...",
    "mood": "...",
    "avoid": "text, logos, clutter, distorted hands",
    "prompt": "..."
  }
}
```

不做：

- 不调用图像生成模型。
- 不生成真实 AI 图片。
- 不做多轮改写。
- 不做风格模板系统。

### 9.10 HTML 渲染模块

建议文件：`podframe/renderer.py`

职责：

- 将 `Result` 渲染成本地 HTML 看板。

输入：

```text
Result
```

输出：

```text
index.html
```

v0.1 必需功能：

- 使用 Jinja2 模板。
- 展示视频标题和基础信息。
- 展示片段卡片列表。
- 每张卡片包含：
  - 时间戳
  - 关键帧
  - 片段标题
  - 摘要
  - 关键词
  - 绘图 prompt
  - B 站跳转链接
- HTML 可以直接从本地文件系统打开。

不做：

- 不做前端框架。
- 不做复杂交互。
- 不做响应式精细适配。
- 不做在线发布。

### 9.11 存储模块

建议文件：`podframe/storage.py`

职责：

- 管理输出目录和文件写入。

v0.1 必需功能：

- 创建输出目录。
- 创建 `frames/` 和 `raw/` 子目录。
- 写入 `result.json`。
- 写入原始 metadata 和 subtitle。
- 提供统一路径生成函数。

不做：

- 不做数据库。
- 不做云存储。
- 不做历史版本管理。

## 10. 推荐项目结构

```text
app.py
requirements.txt

podframe/
  __init__.py
  pipeline.py
  schema.py
  bilibili.py
  subtitle.py
  downloader.py
  segmenter.py
  frame_extractor.py
  prompt_generator.py
  renderer.py
  storage.py

templates/
  board.html.j2

data/
  videos/
  outputs/
```

## 11. 推荐依赖

```text
yt-dlp
ffmpeg
pydantic
jinja2
python-dotenv
openai、anthropic、minimax
```

说明：

- `yt-dlp`：获取视频信息和下载视频。
- `ffmpeg`：抽取关键帧。
- `pydantic`：定义和序列化数据结构。
- `jinja2`：渲染 HTML。
- `python-dotenv`：读取本地 API key。
- `openai`、`anthropic` 或 `minimax`：生成摘要和绘图 prompt。

## 12. CLI 输出示例

成功时：

```text
PodFrame v0.1 started.
Video: 对姚顺宇的4小时访谈：请允许我小疯一下！在Anthropic和Gemini训模型、技术预测、英雄主义已过去
BVID: BV1YR5E6EE9o
Transcript: 1240 items
Segments: 14

Generated:
- data/outputs/BV1YR5E6EE9o/result.json
- data/outputs/BV1YR5E6EE9o/index.html
- data/outputs/BV1YR5E6EE9o/frames/
```

失败时：

```text
Error: This video has no official subtitles. PodFrame v0.1 only supports Bilibili videos with official subtitles.
```

## 13. 实现顺序

建议按以下顺序实现：

### M1：项目骨架和数据结构

实现：

- `app.py`
- `podframe/schema.py`
- `podframe/storage.py`
- `podframe/pipeline.py` 的空流程

验收：

- CLI 能启动。
- 能创建输出目录。
- 能写出空的 `result.json` 样例。

### M2：视频元信息和官方字幕

实现：

- `podframe/bilibili.py`
- `podframe/subtitle.py`

验收：

- 输入有官方字幕的视频 URL，能获取 metadata。
- 能得到标准化 `TranscriptItem` 列表。
- 无官方字幕时能明确报错。

### M3：片段切分

实现：

- `podframe/segmenter.py`

验收：

- 能按默认 90 秒窗口生成 segments。
- 每个 segment 有 `id/start/end/transcript/bilibili_jump_url`。

### M4：视频下载和抽帧

实现：

- `podframe/downloader.py`
- `podframe/frame_extractor.py`

验收：

- 能下载视频。
- 每个 segment 能抽出一张 JPG。
- `segment.frame` 指向正确相对路径。

### M5：LLM 内容生成和 HTML 看板

实现：

- `podframe/prompt_generator.py`
- `podframe/renderer.py`
- `templates/board.html.j2`

验收：

- 每个 segment 有标题、摘要、关键词和绘图 prompt。
- 能生成完整 `result.json`。
- 能生成可本地打开的 `index.html`。

## 14. v0.1 验收清单

- [ ] CLI 支持输入 B 站视频 URL。
- [ ] 能解析 `bvid`、`aid`、`cid`、标题、时长、封面。
- [ ] 能获取官方字幕。
- [ ] 无官方字幕时直接失败并提示 v0.1 限制。
- [ ] 能生成标准化 `transcript`。
- [ ] 能按固定窗口生成 8 到 20 个片段。
- [ ] 能下载视频文件。
- [ ] 能为每个片段抽取关键帧。
- [ ] 能为每个片段生成标题、摘要、关键词。
- [ ] 能为每个片段生成结构化绘图 prompt。
- [ ] 能输出 `result.json`。
- [ ] 能输出 `index.html`。
- [ ] HTML 看板能展示所有片段。
- [ ] HTML 时间戳链接能跳转到 B 站对应时间。

## 15. 后续版本预留

v0.1 的 `Result` 数据结构应保持稳定，方便后续版本扩展：

- v0.2：优化 HTML 看板和交互体验。
- v0.3：Chrome 插件侧边栏。
- v0.4：接入 ASR 支持无官方字幕视频。
- v0.5：接入真实 AI 生图。
- v0.6：支持分享长图、网页发布和 Markdown 导出。

后续功能应优先复用 v0.1 的 `result.json`，不要绕过这份核心数据协议。

## 16. 目标视频

v0.1 以以下视频作为首个验证目标：

| 字段 | 值 |
|---|---|
| URL | https://www.bilibili.com/video/BV1YR5E6EE9o/?spm_id_from=333.337.search-card.all.click&vd_source=f95c7702a566204e67cee7bc0e873a63 |
| BVID | BV1YR5E6EE9o |
| 标题 | 对姚顺宇的4小时访谈：请允许我小疯一下！在Anthropic和Gemini训模型、技术预测、英雄主义已过去 |
| 频道 | 张小珺商业访谈录 |
| 时长 | 约 3 小时 48 分钟 |
| 类型 | 长访谈 / 播客 |

选择理由：

- 时长足够长（3h48m），能验证长视频切分和处理的稳定性。
- 属于典型的知识密度高、回看成本高的播客内容，是 PodFrame 的核心目标场景。
- 有明确的时间线大纲（见下方），适合作为分段质量的参照基准。
- 视频包含官方字幕，符合 v0.1 的输入要求。

视频大纲（来自简介）：

| 时间 | 主题 |
|---|---|
| 00:01:26 | 两个 Shunyu Yao |
| 00:07:15 | 竞争与逃逸 |
| 00:25:22 | "Pre-train 没有到头" |
| 00:35:08 | Coding 的爆发 |
| 00:50:10 | Seedance |
| 00:54:30 | "硬蒸"和"软蒸" |
| 01:04:07 | 机器人 |
| 01:08:45 | 在 Underdog 之地赌一把 |
| 01:19:44 | 非厄米系统与量子物理 |
| 01:36:27 | 高能物理 |
| 01:43:09 | 物理与 AI |
| 01:52:32 | 在 Anthropic 训练 Claude 3.7 和 4.5 |
| 02:35:03 | "AI 本质是简单的" |
| 02:41:10 | 在 Google DeepMind 训练 Gemini 3 |
| 03:01:28 | 技术预测和组织搭建 |

v0.1 的分段结果应与上述大纲有合理对应关系，但不要求精确匹配——固定时间窗口切分是 v0.1 的设计选择，语义分段留给后续版本。
