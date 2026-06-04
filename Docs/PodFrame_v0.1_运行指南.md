# PodFrame v0.1 运行指南

> 本文面向开发者，描述当前代码实现下的端到端流程，与 `Docs/PodFrame_v0.1_产品Spec.md` 中的"应当实现"对齐，但补充了实现层的实际行为（串行、文件落盘、LLM 调用方式等）。

## 1. 一句话流程

```
Bilibili URL
  → 解析元数据 + 刷新 cookie
  → yt-dlp 抓字幕 → normalize → 覆盖率校验
  → 语义切片段（LLM）→ 失败回退固定窗口
  → 落 segments_plan.json
  → 下载视频
  → ffmpeg 每段抽关键帧
  → 每段调一次 LLM 回填 title / summary / insights
  → 全局调一次 LLM 出整片 summary / keywords
  → 落 segments_content.json
  → 写 result.json
  → 渲染自包含的 index.html（帧 base64 内联）
```

整条管线由 `podframe/pipeline.run(url, config)` 编排（`podframe/pipeline.py:43-116`），**单进程、串行、无真正 checkpoint**（只有 global summary 那一层有软缓存）。

## 2. CLI 入口

文件：`app.py`

```bash
# 完整跑
python app.py "https://www.bilibili.com/video/BV1xxxxxxxxx"

# 复用本地 raw/ + frames/，跳过网络阶段
python app.py --from-cache BV1xxxxxxxxx
```

二者**互斥**（`app.py:32-33`），同时给或同时不给都会报错。

可调参数（`app.py:11-26`）：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--output-dir` | `data/outputs` | 输出根目录 |
| `--videos-dir` | `data/videos` | 视频下载目录 |
| `--segment-seconds` | `90` | 分段时间窗（秒）；**仅在回退到固定窗口时使用** |
| `--llm-provider` | `openai` | `openai` / `anthropic` / `minimax` / `deepseek` |
| `--cookies` | `None` | B 站 cookie 字符串（最高优先级） |
| `--cookie-file` | `SESSDATA=` | Netscape 格式 cookie 文件路径（也支持 PodFrame 简单格式） |
| `--browser` | `None` | 从浏览器读 cookie：brave/chrome/edge/firefox/safari/chromium/opera/vivaldi/doubao/zspace |
| `--refresh-cookies` / `--no-refresh-cookies` | on | 是否在跑前把浏览器 cookie 重导出到 `--cookie-file` |
| `--quality` | `best` | 视频清晰度：`best` / `low`（low 省带宽） |

> `PipelineConfig` 还有 `use_semantic=True` 和 `min_segments=3` 字段，但目前**没有对应的 CLI 开关**——需要改源码或写脚本直接调 `run()` 才能调。语义切分失败时自动回退固定窗口。

## 3. 两条入口路径

### 3.1 完整跑 `run(url, config)`

`podframe/pipeline.py:43-116`。所有步骤严格串行，前一步失败立即抛。

### 3.2 复用缓存 `run_from_cache(bvid, config)`

`podframe/pipeline.py:119-172`。适用场景：**只调 prompt 模板 / 分段窗口 / 渲染样式**，不想重抓字幕和重下视频。

跳过：`bilibili.resolve_video`、网络字幕抓取、`downloader.download_video`。

复用判定：
- 从 `data/outputs/<bvid>/raw/metadata.json` 读 `Video`
- 从 `data/outputs/<bvid>/raw/subtitle.json` 重新走 `normalize_subtitle` 得到 `transcript`
- 关键帧走 `_attach_or_extract_frames`（`pipeline.py:299-311`）：如果 `frames/` 下文件名集合 ⊇ 当前 segments 期望的 `{id}_{int(start)}s.jpg` 集合，直接把相对路径写回 `segment.frame`；否则回退到 `frame_extractor.extract_frames`（ffmpeg 抽帧）。
- LLM 段级内容生成与完整路径相同；**全局 summary / keywords** 走 `_load_cached_global_summary`（`pipeline.py:263-286`）：从 `segments_content.json` 顶层 `summary/keywords` 复用——非空就直接搬，否则再调一次全局 LLM。

注意：`run_from_cache` **不读 `segments_plan.json`**，而是重新调 `split_with_fallback` 走语义 + 固定窗口回退。要真正跳过 segmenter 阶段，得让 caller 直接喂 `Segment` 列表。

## 4. 完整路径步骤详解

按 `run()` 实际代码顺序（`podframe/pipeline.py:43-116`）。

### 步骤 1：配置与目录

`PipelineConfig()` 默认构造；`mkdir output_dir / videos_dir`。

### 步骤 2：Cookie 刷新

当 `refresh_cookies=True` 且 `cookie_file` 非空时，调 `subtitle._dump_cookies_to_file(cookie_file, browser)` 把浏览器当前 cookie 重导出。失败时打印到 stderr 并继续（后续步骤会回退到原文件 + 浏览器自动探测）。

### 步骤 3：解析视频元数据

`bilibili.resolve_video(url)` → `Video(bvid, aid, cid, title, duration, cover, source="bilibili")`。

使用 `yt-dlp --no-download --dump-json` 获取元信息。如果 yt-dlp 未返回 `cid`，回退到 `https://api.bilibili.com/x/web-interface/view?bvid=...` API 获取。

落盘：`data/outputs/<bvid>/raw/metadata.json`（`pipeline.py:60-72`）。

### 步骤 4：抓字幕

`subtitle.fetch_official_subtitle(video, ...)`（`podframe/subtitle.py:25-75`）：

1. 校验 `video.cid`——无则抛 `SubtitleNotFoundError`。
2. **Cookie 解析顺序**：`cookies` 字符串 → `cookie_file`（Netscape/PodFrame 简单格式）→ `_get_browser_cookies(browser)` 兜底。任一环节拿不到 cookie 同样抛 `SubtitleNotFoundError`。
3. 调 `_fetch_subtitle_via_ytdlp`：临时目录里把 cookie 转成 Netscape 落盘，然后 `subprocess.run(["yt-dlp", "--write-sub", "--sub-lang", "ai-zh", "--skip-download", "--cookies", ...])`，120s 超时；产物 SRT 由 `_parse_srt` 解析为 `[{from, to, content}, ...]`。
4. 包成 `{"type":"AIsubtitle","lang":"zh","source":"yt-dlp","body":[...]}`，落 `raw/subtitle.json`。
5. `normalize_subtitle(...)` → `list[TranscriptItem]`。
6. `_ensure_coverage(transcript, video.duration)`：覆盖度过低直接 `SubtitleNotFoundError`。

落盘：`raw/subtitle.json`（yt-dlp 包装格式）+ `raw/transcript.json`（归一化后的 pydantic 列表，`pipeline.py:81-88`）。

### 步骤 5：分段（语义 + 固定窗口回退）

`split_with_fallback(video, transcript, config)`（`pipeline.py:175-205`）：

- `use_semantic=False` → 直接 `segmenter.split_transcript(video, transcript, segment_seconds)`，返回 `("fixed", ...)`。
- 否则先试 `prompt_generator.generate_semantic_segments(video, transcript, provider, min_segments=3)`——LLM 出语义切分，返回 `("semantic", ...)`。验证逻辑（`validate_semantic_segments`）：
  - 至少 `min_segments` 个片段
  - 时间戳单调递增、不重叠
  - 超过 15 分钟的段自动等分
- LLM 抛 `LLMGenerationError` 时 `print` 到 stderr，回退到 `segmenter.split_transcript(...)`，返回 `("fixed", ...)`。

固定窗口切片规则（`segmenter.py`）：
- 从 `t=0` 起，每 `segment_seconds` 秒切一刀，最后一片可能不足窗口
- id 格式 `seg_001 / seg_002 / ...`（三位零填充）
- 字幕入选条件 `item.end > start and item.start < end`——**任意重叠就纳入**
- `transcript = "".join(window_texts)`——直接拼接
- `bilibili_jump_url = f"https://www.bilibili.com/video/{bvid}?t={int(start)}"`

切完后，每个 segment 的 `title / summary / insights / frame` 都还是空/默认值，等后续步骤填充。

### 步骤 6：落 segments_plan.json

`_write_segments_plan(...)`（`pipeline.py:208-228`）写 `data/outputs/<bvid>/segments_plan.json`，只持久化 `id / start / end / chapter + source`——是 stage 1 的"纯规划层快照"，不含 frame、不含 LLM 内容。

**当前实现里没有代码再读回这个文件**——`run_from_cache` 仍会重新调 `split_with_fallback`。这个文件是给用户/审计看的"分段规划长什么样"。

### 步骤 7：下载视频

`downloader.download_video(video, config.videos_dir, cookies, quality)` → `Path`（`videos_dir/<bvid>.mp4`）。

### 步骤 8：每段抽关键帧

`frame_extractor.extract_frames(video_path, segments, frames_dir)`（`podframe/frame_extractor.py`）：
- `frame_time_for_segment(seg) = seg.start + min(5.0, (seg.end - seg.start) * 0.2)`。
- 逐段 `subprocess.run(["ffmpeg", "-y", "-ss", t, "-i", video, "-frames:v", "1", "<id>_<int(start)>s.jpg"])`。
- 返回 `model_copy(update={"frame": "frames/<id>_<int(start)>s.jpg"})` 的新 segments。

### 步骤 9：段级 LLM 内容生成

`prompt_generator.generate_segment_content(video, segments, provider=...)`（`pipeline.py:94`）——**每段调一次 LLM**，N 个 segment 串行 N 次请求。

`generate_one_segment_content`（`podframe/prompt_generator.py`）：
- `build_prompt(video, segment)` 组装 prompt（标题、时长、起止、本段 transcript + chapter）。
- 按 `provider` 分发到 `_call_openai` / `_call_anthropic` / `_call_minimax` / `_call_deepseek`，均走 `_call_with_retry`（失败重试 3 次）。
- 解析 JSON `{title, summary, insights?}`：`insights` 可为 `null`（纯过渡段），非空时 `concept / explanation / image_prompt`（含 7 个字段）必须齐全，否则 `LLMGenerationError`。
- 用 `model_copy(update={...})` 写回 `title / summary / insights`。

各 provider 实际行为：

| Provider | 调用入口 | 消息结构 | 是否用 tool_use | 特殊说明 |
|---|---|---|---|---|
| `openai` | `_call_openai` | `chat.completions.create`，单条 `user`，`temperature=0.2`，`response_format=json_object` | 否，直接解析文本 JSON | 解析失败重试 3 次 |
| `anthropic` | `_call_anthropic` → `_messages_create_tooled` | `messages.create`，`tools=[emit_segment]`，`tool_choice` 强制 tool，`max_tokens=2000` | 是，工具名 `emit_segment` | 同上 |
| `minimax` | `_call_minimax` | 同 anthropic，base_url 默认 `https://api.minimaxi.com/anthropic`，模型 `MiniMax-M3` | 是 | 同上 |
| `deepseek` | `_call_deepseek` | OpenAI 兼容 chat completions | 否，JSON 文本路径 | `thinking` 开关可调（段级默认关） |

注意：
- **没有 system 消息**，所有指令都在 user prompt 里。
- `max_tokens=2000` 写死（段级）；全局调用另算，见步骤 10。
- `temperature` 仅 OpenAI/DeepSeek 显式设为 `0.2`，其他 provider 取 SDK 默认。
- `_extract_payload` 优先取 `tool_use.input`，回退到 JSON 文本——即使 `minimax` 的 tool_use 失败，文本路径也能兜底。

### 步骤 10：全局 LLM 摘要

`prompt_generator.generate_global_summary(video, segments, provider)`（`pipeline.py:95-97`）：
- 提示词只引用每段的 `chapter + summary`（不是整段 transcript），要求输出一句中文 ≤60 字总结 + 3–8 个中文关键词。
- 同样 4 选 1 的 provider；**`deepseek` 路径默认 `thinking=False`**。
- 全局调用 `max_tokens=600`（段级是 2000）。
- 返回 `(global_summary, global_keywords)`。

### 步骤 11：落 segments_content.json + 写 result.json

`_write_segments_content(...)`（`pipeline.py:231-260`）落 `data/outputs/<bvid>/segments_content.json`，含 `{summary, keywords, segments: [{id, title, summary, insights}]}`——是 stage 2 的完整快照，足以重建 `Result` 的 top-level 字段（也是 `run_from_cache` 复用 global summary 的来源）。

`storage.write_result_json(result, paths.result_json)` 写 `result.json`。

### 步骤 12：渲染自包含的 index.html

`renderer.render_html(result, "templates/board.html.j2", paths.index_html, video_output_dir=paths.video_output_dir)`（`podframe/renderer.py`）：
- Jinja2 + `FileSystemLoader`。
- 自定义全局 `frame_data_uri(rel)`：把每帧 JPEG **base64 内联**为 `data:image/jpeg;base64,…`，使最终 `index.html` 单文件即可打开，无外部资源依赖。
- 模板路径在 `run` 和 `run_from_cache` 里都**写死为 `templates/board.html.j2`**，目前没有 `--template` 之类的可选项。

CLI 退出前在 `app.py:53-63` 把所有产物路径打印给用户。

## 5. 输出目录结构

```
data/outputs/<bvid>/
├── index.html              # 本地看板，Jinja2 渲染，帧 base64 内联，自包含
├── result.json             # 核心结构化产物，含 video + segments + global_summary/keywords
├── segments_plan.json      # 步骤 6 落盘，纯分段规划（id/start/end/chapter + source）
├── segments_content.json   # 步骤 11 落盘，stage 2 快照（段级 LLM 内容 + 全局 summary/keywords）
├── frames/
│   ├── seg_001_0s.jpg
│   ├── seg_002_90s.jpg
│   └── ...
└── raw/
    ├── metadata.json       # 步骤 3 落盘
    ├── subtitle.json       # 步骤 4 落盘（yt-dlp 包装格式）
    └── transcript.json     # 步骤 4 落盘（归一化后的 TranscriptItem 列表）

data/videos/
└── <bvid>.mp4              # 步骤 7 落盘，所有抽帧的源头
```

`raw/metadata.json` 和 `raw/subtitle.json` 是 `run_from_cache` 的**复用前提**——任何一份缺失都会让缓存路径直接失败。`raw/transcript.json` 在每次 run 时都会被重写。

## 6. 运行时特征与已知行为

1. **完全串行**——LLM 是 N+1 次顺序请求（N 段 + 1 全局），视频下载和字幕抓取彼此独立但没并发执行。视频越长，等待时间近似线性增长。
2. **没有真正的断点续跑**——`raw/` 之前的产物在中间失败后还在，但 `result.json` 不会被写。靠 `run_from_cache` 手动重连，且 `run_from_cache` 不会跳过 segmenter（它不读 `segments_plan.json`）。
3. **唯一的"软缓存"是 global summary**——`run_from_cache` 看到 `segments_content.json` 顶层有非空 `summary/keywords` 就直接搬，不再调全局 LLM。**段级 LLM 内容不会复用**，每次都会重跑。
4. **没有 token 预算控制**——段级 `max_tokens=2000`，全局 `max_tokens=600`，都写死在代码中。
5. **没有提示模板版本管理**——`build_prompt` 字符串直接拼装，改 prompt 只能改源码 + 重跑 LLM 阶段。
6. **LLM 输出校验薄弱**——`parse_image_prompt` 只校验 7 个字段**存在性**，不校验内容长度、不校验语言（`image_prompt` 应为英文，`title/summary/concept/explanation` 应为中文，只在 prompt 里口头要求，代码不强制）。
7. **字幕"是否官方"是硬门槛**——v0.1 不会回退到 ASR，无字幕直接抛 `SubtitleNotFoundError`。
8. **抽帧时间由 `frame_extractor` 决定**——`start + min(5, duration * 0.2)`，不是 segment 起点。
9. **双分段策略**——默认 LLM 语义分段（`use_semantic=True`），失败时自动回退固定窗口。
10. **Cookie 三段优先级**——`--cookies` 字符串 > `--cookie-file` 文件 > `--browser` 浏览器探测。`--no-refresh-cookies` 时不会重写 `--cookie-file`，但浏览器探测仍按 `--browser` 走。

## 7. 调 prompt / 改分段的推荐工作流

1. 跑一次完整路径，确认 `data/outputs/<bvid>/raw/` 和 `frames/` 齐全。
2. 后续迭代只跑：
   ```bash
   python app.py --from-cache <bvid> --llm-provider deepseek --segment-seconds 60
   ```
   跳过网络阶段，只重跑 segmenter → 帧复用判定 → 段级 LLM →（全局 summary 从 cache 复用）→ render。
3. 改帧规则或视频源时，需要先 `rm -rf data/outputs/<bvid>/frames`，让 `_attach_or_extract_frames` 回退到 ffmpeg 抽帧。
4. 想强制重跑全局 LLM 时，`rm data/outputs/<bvid>/segments_content.json` 即可（下次 `run_from_cache` 会再调一次）。

## 8. 失败时怎么定位

按步骤对应模块去查：

| 失败现象 | 步骤 | 看哪个文件 |
|---|---|---|
| URL 解析失败 / 拿不到 bvid | 3 | `podframe/bilibili.py` |
| `SubtitleNotFoundError`（无字幕 / 覆盖度过低 / cookie 拿不到） | 4 | `podframe/subtitle.py` |
| 语义切分失败 → 自动回退固定窗口 | 5 | `podframe/prompt_generator.py`（`generate_semantic_segments`） |
| segments 数量异常 | 5 | `podframe/segmenter.py`、`podframe/prompt_generator.py` |
| 抽帧缺失 / ffmpeg 报错 | 8 | `podframe/frame_extractor.py` |
| `LLMGenerationError` / JSON 解析失败 | 9、10 | `podframe/prompt_generator.py` |
| 模板渲染报错 / base64 内联失败 | 12 | `podframe/renderer.py`、`templates/board.html.j2` |

`raw/metadata.json` 和 `raw/subtitle.json` 是步骤 3/4 的快照，任何"网络变了"或"返回结构变了"的怀疑，先看这两份。
