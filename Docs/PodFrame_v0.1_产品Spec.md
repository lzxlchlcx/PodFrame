# PodFrame v0.1 产品 Spec

## 1. 版本定位

PodFrame v0.1 是一个本地 CLI Demo，用于验证从 B 站长视频生成视觉化内容看板的核心数据管线。

v0.1 不做完整产品形态，不做 Chrome 插件，不做 Web 服务，不做用户系统，也不做 ASR 兜底。它只支持已经带有 B 站官方字幕（含 AI 字幕）的视频。

## 2. 一句话定义

输入一个带官方或 AI 字幕的 B 站视频链接，PodFrame v0.1 自动生成一份包含视频信息、片段摘要、核心概念、关键帧和 AI 绘图 prompt 的结构化 JSON，渲染成自包含的 HTML 看板，并附带全局视频摘要和关键词。

## 3. 目标用户

v0.1 面向产品验证和内部 Demo，不面向普通终端用户。

主要使用者是：

- 产品设计者：验证"长视频转图文看板"的体验是否成立。
- 开发者：验证 B 站字幕、视频下载、抽帧和 LLM 生成链路是否能跑通。
- 内容创作者：初步判断生成结果是否具备浏览、回看、二次传播价值。

## 4. 核心目标

v0.1 的目标是跑通一条最小可用的数据管线：

```text
B 站视频 URL
  → 视频元信息
  → 官方/AI 字幕
  → 语义分段（LLM），失败回退固定窗口
  → 关键视频帧
  → 片段标题 / 摘要 / 核心概念 / 绘图 prompt
  → 全局摘要 + 全局关键词
  → result.json
  → index.html（帧 base64 内联，自包含）
```

成功标准：

- 能通过 CLI 输入一个 B 站视频链接。
- 能识别并处理有官方或 AI 字幕的视频。
- 能输出标准化字幕列表。
- 能生成合理的语义分段（LLM 驱动，固定窗口兜底）。
- 每个片段包含时间戳、摘要、核心概念、关键帧和绘图 prompt。
- 能生成全局视频摘要和关键词。
- 能生成本地 `result.json`。
- 能生成本地自包含的 `index.html` 看板。
- 看板中的片段能跳转回 B 站原视频对应时间点。

## 5. 非目标

v0.1 明确不做：

- 不支持无字幕的视频。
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

## 6. 用户流程

### 6.1 完整运行

用户在命令行输入：

```bash
python app.py "https://www.bilibili.com/video/BV1YR5E6EE9o"
```

程序执行：

1. 解析 B 站 URL。
2. 获取视频基础信息。
3. 刷新浏览器 cookie（如果配置了 `--browser`）。
4. 获取官方/AI 字幕。
5. 将字幕清洗为统一格式。
6. 语义分段（LLM 驱动，失败回退固定窗口）。
7. 下载视频文件。
8. 为每个片段抽取一张关键帧。
9. 调用 LLM 为每个片段生成标题、摘要和核心概念（含绘图 prompt）。
10. 调用 LLM 生成全局视频摘要和关键词。
11. 输出 `result.json`。
12. 渲染自包含的 `index.html`（帧 base64 内联）。
13. 在命令行打印输出路径。

### 6.2 缓存重运行

如果已有下载产物，可以跳过网络阶段直接重跑分段和 LLM：

```bash
python app.py --from-cache BV1YR5E6EE9o
```

程序跳过：视频元信息获取、字幕抓取、视频下载。复用 `raw/` 下的缓存数据，重新运行分段 → 抽帧（或复用已有帧）→ LLM 内容生成 → 渲染。

### 6.3 无字幕流程

如果视频没有官方或 AI 字幕，程序直接失败，并提示：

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
  segments_plan.json
  segments_content.json
  frames/
    seg_001_120s.jpg
    seg_002_240s.jpg
  raw/
    metadata.json
    subtitle.json
    transcript.json
```

说明：

- `result.json` 是核心结构化产物。
- `index.html` 是本地自包含看板（帧 base64 内联，无外部资源依赖）。
- `segments_plan.json` 是分段规划快照（id/start/end/chapter + source）。
- `segments_content.json` 是 LLM 内容快照（全局摘要/关键词 + 段级标题/摘要/insights）。
- `frames/` 存储每个片段对应的视频原始帧。
- `raw/metadata.json` 存储视频元信息原始结果。
- `raw/subtitle.json` 存储字幕原始结果（yt-dlp 包装格式）。
- `raw/transcript.json` 存储归一化后的 TranscriptItem 列表。

`raw/metadata.json` 和 `raw/subtitle.json` 是 `--from-cache` 路径的复用前提。

## 8. 核心数据结构

### 8.1 Result

```json
{
  "video": {},
  "segments": [],
  "global_summary": "一句话总结整段视频（中文，不超过 60 个字）",
  "global_keywords": ["关键词1", "关键词2"]
}
```

### 8.2 Video

```json
{
  "url": "https://www.bilibili.com/video/BV1YR5E6EE9o",
  "bvid": "BV1YR5E6EE9o",
  "aid": 123456,
  "cid": 123456789,
  "title": "对姚顺宇的4小时访谈",
  "duration": 13680.7,
  "cover": "https://...",
  "source": "bilibili"
}
```

字段说明：

- `url`：原始输入链接。
- `bvid`：B 站 BV 号。
- `aid`：B 站 aid（可为 null）。
- `cid`：B 站 cid，用于获取字幕和视频资源（可为 null）。
- `title`：视频标题。
- `duration`：视频时长，单位秒。
- `cover`：视频封面 URL（可为 null）。
- `source`：固定为 `bilibili`。

### 8.3 TranscriptItem

```json
{
  "start": 12.4,
  "end": 18.7,
  "text": "我是姚顺宇，之前在 Anthropic 做过后训练。"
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
  "transcript": "该片段内合并后的字幕文本。",
  "frame": "frames/seg_001_120s.jpg",
  "insights": {
    "concept": "竞争性逃逸",
    "explanation": "姚顺宇用这个概念描述AI研究者在不同机构间跳转的现象，背后是对研究自由度和影响力的追求。",
    "image_prompt": {
      "visual_type": "editorial illustration",
      "main_subject": "AI researcher at a crossroads between two paths",
      "scene": "a young researcher standing at a fork in the road",
      "style": "clean tech magazine illustration, soft lighting",
      "mood": "thoughtful, contemplative",
      "avoid": "text, logos, clutter, distorted hands",
      "prompt": "A clean editorial illustration..."
    }
  },
  "bilibili_jump_url": "https://www.bilibili.com/video/BV1YR5E6EE9o?t=120",
  "chapter": "竞争与逃逸"
}
```

字段说明：

- `id`：片段 ID，格式为 `seg_001`。
- `start`：片段开始时间，单位秒。
- `end`：片段结束时间，单位秒。
- `title`：LLM 生成的片段标题（中文）。
- `summary`：LLM 生成的片段摘要（中文，1-2 句，≤120 字）。
- `transcript`：该片段包含的字幕文本。
- `frame`：相对 `index.html` 的关键帧路径。
- `insights`：核心概念（可为 null，纯过渡段无 insights）。包含：
  - `concept`：核心概念名称（中文，5-15 字）。
  - `explanation`：概念解释（中文，1-3 句）。
  - `image_prompt`：结构化绘图 prompt。
- `bilibili_jump_url`：跳转原视频对应时间点的链接。
- `chapter`：语义分段时 LLM 生成的章节标题（固定窗口时为空）。

### 8.5 ImagePrompt

```json
{
  "visual_type": "editorial illustration",
  "main_subject": "AI researcher at a crossroads between two paths",
  "scene": "a young researcher standing at a fork in the road",
  "style": "clean tech magazine illustration, soft lighting, modern composition",
  "mood": "thoughtful, contemplative, slightly dramatic",
  "avoid": "text, logos, clutter, distorted hands",
  "prompt": "A clean editorial illustration about an AI researcher choosing between two paths..."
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

文件：`app.py`

职责：

- 接收 B 站视频 URL 或 `--from-cache` BVID。
- 解析可选参数。
- 调用主 pipeline。
- 打印运行结果和输出路径。

输入：

```text
python app.py <bilibili_url>
python app.py --from-cache <bvid>
```

两个入口互斥。

可选参数：

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--output-dir` | `data/outputs` | 输出根目录 |
| `--videos-dir` | `data/videos` | 视频下载目录 |
| `--segment-seconds` | `90` | 固定窗口分段大小（秒） |
| `--llm-provider` | `openai` | LLM 提供方 |
| `--cookies` | 无 | 手动粘贴的 cookie 字符串 |
| `--cookie-file` | `SESSDATA=` | cookie 文件路径（Netscape 或 PodFrame 简单格式） |
| `--browser` | 无 | 浏览器名称，自动读取 cookie |
| `--refresh-cookies` / `--no-refresh-cookies` | 开 | 运行前是否重新导出浏览器 cookie |
| `--quality` | `best` | 视频画质：`best` 或 `low` |

v0.1 必需功能：

- 校验用户传入 URL 或 BVID（二选一）。
- 调用 `pipeline.run(url)` 或 `pipeline.run_from_cache(bvid)`。
- 在成功后输出所有产物路径。
- 在失败时输出清晰错误信息。

不做：

- 不做交互式命令行。
- 不做多视频批处理。
- 不做后台任务。

### 9.2 Pipeline 编排模块

文件：`podframe/pipeline.py`

职责：

- 串联完整处理流程。
- 保持流程清晰，不承载具体实现细节。

核心流程（`run`）：

```text
resolve_video
  → 刷新 cookie
  → fetch_official_subtitle
  → normalize + 覆盖率校验
  → split_with_fallback（语义 + 固定窗口回退）
  → download_video
  → extract_frames
  → generate_segment_content
  → generate_global_summary
  → write_result_json
  → render_html
```

缓存流程（`run_from_cache`）：

```text
load metadata + subtitle from raw/
  → split_with_fallback
  → attach_or_extract_frames
  → generate_segment_content
  → 复用或生成 global_summary
  → write_result_json
  → render_html
```

v0.1 必需功能：

- 接收 URL 和配置，或 BVID 进行缓存重跑。
- 创建输出目录。
- 调用各模块完成处理。
- 返回最终 `Result`。

不做：

- 不做重试框架。
- 不做任务状态持久化。
- 不做异步并发编排。

### 9.3 Schema 模块

文件：`podframe/schema.py`

职责：

- 定义 v0.1 的核心数据结构。
- 保证 JSON 输出字段稳定。

模型：

- `Video`
- `TranscriptItem`
- `ImagePrompt`
- `SegmentInsight`
- `Segment`
- `Result`

v0.1 必需功能：

- 支持序列化为 JSON（Pydantic `model_dump_json`）。
- 支持从内部 Python 对象生成标准输出。
- 字段命名与产品 spec 保持一致。

不做：

- 不做数据库 ORM。
- 不做复杂版本迁移。

### 9.4 B 站视频解析模块

文件：`podframe/bilibili.py`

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
- 获取 `title`、`duration`、`cover`、`aid`、`cid`（cid 缺失时回退到 B 站 API）。
- 使用 yt-dlp `--dump-json` 获取元信息。
- 所有请求附带浏览器 User-Agent 和 Referer。

不做：

- 不支持合集复杂分 P 选择。
- 不支持番剧、课程、直播回放等非标准视频形态。
- 不处理登录态依赖内容。

### 9.5 官方字幕模块

文件：`podframe/subtitle.py`

职责：

- 获取 B 站官方字幕（含 AI 字幕）。
- 将字幕转换成统一的 `TranscriptItem` 列表。

输入：

```text
Video + cookies 配置
```

输出：

```text
list[TranscriptItem]
```

v0.1 必需功能：

- 通过 yt-dlp `--write-sub --sub-lang ai-zh --skip-download` 获取字幕。
- 解析 SRT 格式字幕为统一结构：`start/end/text`。
- 支持人工字幕和 AI 字幕（ai-zh）。
- 校验字幕覆盖率（≥80%），过低则报错。
- 保存原始字幕到 `raw/subtitle.json`，归一化后保存到 `raw/transcript.json`。
- 如果无字幕或覆盖率不足，抛出 `SubtitleNotFoundError`。

Cookie 解析优先级：

1. `--cookies` 字符串（最高优先级）
2. `--cookie-file` 文件（Netscape 或 PodFrame 简单格式）
3. `--browser` 浏览器自动探测（支持豆包/Chrome/Brave/Edge/Firefox/Safari/Chromium/Opera/Vivaldi/zspace）

不做：

- 不做 ASR。
- 不做机器翻译。
- 不做字幕纠错。

### 9.6 视频下载模块

文件：`podframe/downloader.py`

职责：

- 下载用于抽帧的视频文件。

输入：

```text
Video + cookies + quality
```

输出：

```text
data/videos/{bvid}.mp4
```

v0.1 必需功能：

- 使用 `yt-dlp` 下载视频。
- 支持 `best`（最高画质）和 `low`（最低画质节省带宽）两种模式。
- 所有请求附带浏览器 User-Agent 和 Referer。
- 将视频保存到本地固定路径。
- 返回本地视频路径。

不做：

- 不做转码优化。
- 不做缓存淘汰。

### 9.7 片段切分模块

文件：`podframe/segmenter.py` + `podframe/prompt_generator.py`

职责：

- 将字幕切分为适合看板展示的片段。

输入：

```text
Video + list[TranscriptItem]
```

输出：

```text
list[Segment]
```

v0.1 采用双策略：

**策略 1：LLM 语义分段（默认）**

调用 LLM 分析完整字幕，输出语义章节边界。每个片段由 LLM 命名 `chapter`。特点：

- 片段时长通常 5-10 分钟，由内容决定。
- 验证结果中超过 15 分钟的段会被自动等分。
- 需要至少 3 个片段。
- 失败时自动回退策略 2。

**策略 2：固定窗口分段（回退）**

从 `t=0` 起，每 `segment_seconds` 秒切一刀。特点：

- 默认 90 秒一个片段，可通过 `--segment-seconds` 调整。
- 最后一片可能不足窗口。
- 不含 `chapter` 字段。

两种策略共同规则：

- 片段 ID 格式 `seg_001 / seg_002 / ...`（三位零填充）。
- 字幕入选条件：与片段时间范围有任意重叠即纳入。
- `bilibili_jump_url = f"https://www.bilibili.com/video/{bvid}?t={int(start)}"`。

不做：

- 不做多轮语义优化。
- 不做人工标注边界。

### 9.8 关键帧抽取模块

文件：`podframe/frame_extractor.py`

职责：

- 为每个片段抽取一张视频原始帧。

输入：

```text
video_path + list[Segment]
```

输出：

```text
frames/*.jpg
```

v0.1 必需功能：

- 使用 `ffmpeg` 抽帧。
- 抽帧时间：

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

文件：`podframe/prompt_generator.py`

职责：

- 基于片段字幕生成展示内容。

输入：

```text
Video + list[Segment]
```

输出：

```text
补全 title / summary / insights 的 list[Segment]
```

v0.1 必需功能：

- 为每个片段生成中文标题（`title`）。
- 为每个片段生成中文摘要（`summary`，1-2 句，≤120 字）。
- 为有实质内容的片段生成核心概念（`insights`），纯过渡段 `insights` 为 null。
- `insights` 包含 `concept`（中文概念名）、`explanation`（中文解释）和 `image_prompt`（英文绘图 prompt）。
- 每段独立调用一次 LLM，串行执行。
- 解析失败时重试 3 次。

支持的 LLM 提供方：

| Provider | 调用方式 | 推荐模型 |
|---|---|---|
| `openai` | OpenAI SDK，`response_format=json_object` | `gpt-4o-mini`（默认） |
| `anthropic` | Anthropic SDK，`tool_use` 强制结构输出 | `claude-sonnet-4-20250514`（默认） |
| `minimax` | Anthropic SDK + 兼容 API | `MiniMax-M3`（默认） |
| `deepseek` | OpenAI SDK + 兼容 API，可选 thinking 模式 | `deepseek-v4-flash`（默认） |

每个 provider 通过环境变量配置 API key 和模型：

| 环境变量 | Provider |
|---|---|
| `OPENAI_API_KEY` / `OPENAI_MODEL` | openai |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` | anthropic |
| `MINIMAX_API_KEY` / `MINIMAX_MODEL` / `MINIMAX_BASE_URL` | minimax |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_MODEL` / `DEEPSEEK_BASE_URL` | deepseek |

不做：

- 不调用图像生成模型。
- 不生成真实 AI 图片。
- 不做多轮改写。
- 不做风格模板系统。

### 9.10 全局摘要模块

文件：`podframe/prompt_generator.py`

职责：

- 生成整段视频的全局摘要和关键词。

输入：

```text
Video + list[Segment]（已有 chapter + summary）
```

输出：

```text
(global_summary, global_keywords)
```

v0.1 必需功能：

- 生成一句中文全局摘要（≤60 字）。
- 生成 3-8 个中文全局关键词。
- 输入只引用每段的 `chapter + summary`，不重传整段 transcript。
- 与段级 LLM 使用相同的 provider 分发逻辑。
- 全局调用 `max_tokens=600`（段级是 2000）。

### 9.11 HTML 渲染模块

文件：`podframe/renderer.py` + `templates/board.html.j2`

职责：

- 将 `Result` 渲染成本地 HTML 看板。

输入：

```text
Result
```

输出：

```text
index.html（自包含，帧 base64 内联）
```

v0.1 必需功能：

- 使用 Jinja2 模板。
- 展示视频标题和基础信息。
- 展示全局摘要和全局关键词。
- 展示片段卡片列表。
- 每张卡片包含：
  - 关键帧（base64 内联）
  - 片段标题
  - 时间戳（跳转 B 站链接）
  - 摘要
  - 核心概念和解释（如有 insights）
  - 绘图 prompt（如有 insights）
- HTML 无外部资源依赖，单文件可直接打开。

不做：

- 不做前端框架。
- 不做复杂交互。
- 不做在线发布。

### 9.12 存储模块

文件：`podframe/storage.py`

职责：

- 管理输出目录和文件写入。

v0.1 必需功能：

- 创建输出目录（`video_output_dir`、`frames/`、`raw/`）。
- 写入 `result.json`。
- 写入原始 metadata、subtitle、transcript。
- 写入 `segments_plan.json`（分段规划快照）。
- 写入 `segments_content.json`（LLM 内容快照）。
- 提供统一路径生成函数（`OutputPaths`）。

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

scripts/
  test_subtitle_e2e.py
  verify_doubao_decrypt.py

tests/
  test_core.py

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
openai
anthropic
browser_cookie3
pycryptodome
```

说明：

- `yt-dlp`：获取视频信息和下载视频、获取字幕。
- `ffmpeg`：抽取关键帧。
- `pydantic`：定义和序列化数据结构。
- `jinja2`：渲染 HTML。
- `python-dotenv`：读取本地 API key。
- `openai`：调用 OpenAI / DeepSeek API。
- `anthropic`：调用 Anthropic / MiniMax API。
- `browser_cookie3`：从浏览器自动读取 cookies。
- `pycryptodome`：解密豆包浏览器的加密 cookies。

## 12. CLI 输出示例

成功时：

```text
PodFrame v0.1 completed.
Video: 对姚顺宇的4小时访谈：请允许我小疯一下！
BVID: BV1YR5E6EE9o
Segments: 14
Generated:
- data/outputs/BV1YR5E6EE9o/result.json
- data/outputs/BV1YR5E6EE9o/index.html
- data/outputs/BV1YR5E6EE9o/frames
- data/outputs/BV1YR5E6EE9o/segments_plan.json
- data/outputs/BV1YR5E6EE9o/segments_content.json
- data/outputs/BV1YR5E6EE9o/raw/transcript.json
```

失败时（无字幕）：

```text
Error: This video has no official subtitles. PodFrame v0.1 only supports Bilibili videos with official subtitles.
```

## 13. Cookie 管理

B 站字幕需要登录态 cookies。PodFrame 支持三种 cookie 提供方式：

1. **手动粘贴**：`--cookies "SESSDATA=xxx; buvid3=yyy; ..."`。从浏览器 DevTools → Network → 任意请求的 Request Headers 复制 `Cookie:` 整行。
2. **浏览器自动读取**：`--browser doubao`（或其他浏览器名）。支持豆包、Chrome、Brave、Edge、Firefox、Safari、Chromium、Opera、Vivaldi、zspace。
3. **Cookie 文件**：`--cookie-file cookies.txt`。支持 Netscape 格式和 PodFrame 简单格式。

豆包浏览器使用非标准 Keychain 加密（`Doubao MAS Browser Safe Storage`），PodFrame 已实现完整的 AES-128-CBC 解密支持（详见项目知识库）。

## 14. 实现顺序

v0.1 按以下顺序实现完毕：

### M1：项目骨架和数据结构 ✅

- `app.py`、`podframe/schema.py`、`podframe/storage.py`、`podframe/pipeline.py`

### M2：视频元信息和官方字幕 ✅

- `podframe/bilibili.py`、`podframe/subtitle.py`

### M3：片段切分 ✅

- `podframe/segmenter.py`、语义分段逻辑

### M4：视频下载和抽帧 ✅

- `podframe/downloader.py`、`podframe/frame_extractor.py`

### M5：LLM 内容生成和 HTML 看板 ✅

- `podframe/prompt_generator.py`、`podframe/renderer.py`、`templates/board.html.j2`

### M6：缓存路径和优化 ✅

- `run_from_cache`、`segments_plan.json`、`segments_content.json`
- 豆包 cookie 解密、`--quality` 参数

## 15. 验收清单

- [x] CLI 支持输入 B 站视频 URL。
- [x] 能解析 `bvid`、`aid`、`cid`、标题、时长、封面。
- [x] 能获取官方字幕（含 AI 字幕）。
- [x] 无字幕时直接失败并提示 v0.1 限制。
- [x] 能生成标准化 transcript。
- [x] 能通过 LLM 语义分段生成合理片段（固定窗口回退）。
- [x] 能下载视频文件。
- [x] 能为每个片段抽取关键帧。
- [x] 能为每个片段生成标题、摘要。
- [x] 能为有实质内容的片段生成核心概念和结构化绘图 prompt。
- [x] 能生成全局视频摘要和关键词。
- [x] 能输出 `result.json`。
- [x] 能输出自包含 `index.html`（帧 base64 内联）。
- [x] HTML 看板能展示所有片段。
- [x] HTML 时间戳链接能跳转到 B 站对应时间。
- [x] 支持 `--from-cache` 缓存重跑。
- [x] 支持四种 LLM 提供方（openai / anthropic / minimax / deepseek）。

## 16. 后续版本预留

v0.1 的 `Result` 数据结构应保持稳定，方便后续版本扩展：

- v0.2：优化 HTML 看板和交互体验。
- v0.3：Chrome 插件侧边栏。
- v0.4：接入 ASR 支持无字幕视频。
- v0.5：接入真实 AI 生图。
- v0.6：支持分享长图、网页发布和 Markdown 导出。

后续功能应优先复用 v0.1 的 `result.json`，不要绕过这份核心数据协议。

## 17. 目标视频

v0.1 以以下视频作为首个验证目标：

| 字段 | 值 |
|---|---|
| URL | https://www.bilibili.com/video/BV1YR5E6EE9o |
| BVID | BV1YR5E6EE9o |
| 标题 | 对姚顺宇的4小时访谈：请允许我小疯一下！在Anthropic和Gemini训模型、技术预测、英雄主义已过去 |
| 频道 | 张小珺商业访谈录 |
| 时长 | 约 3 小时 48 分钟 |
| 类型 | 长访谈 / 播客 |
| 字幕 | AI 字幕（ai-zh） |

选择理由：

- 时长足够长（3h48m），能验证长视频切分和处理的稳定性。
- 属于典型的知识密度高、回看成本高的播客内容，是 PodFrame 的核心目标场景。
- 视频包含 AI 官方字幕，符合 v0.1 的输入要求。
