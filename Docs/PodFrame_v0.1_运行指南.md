# PodFrame v0.1 运行指南

> 本文面向开发者,描述当前代码实现下的端到端流程,与 `Docs/PodFrame_v0.1_产品Spec.md` 中的“应当实现”对齐,但补充了实现层的实际行为(串行、文件落盘、LLM 调用方式等)。

## 1. 一句话流程

```
Bilibili URL
  → 解析元数据
  → 抓官方字幕
  → 固定窗口切片段
  → 下载视频 + 抽关键帧
  → 每片段调一次 LLM 回填 title / summary / keywords / image_prompt
  → 写 result.json
  → 渲染 index.html
```

整条管线由 `podframe/pipeline.run(url, config)` 编排(`podframe/pipeline.py:34-72`),**单进程、串行、无 checkpoint、无并发**。

## 2. CLI 入口

文件:`app.py`

```bash
# 完整跑
python app.py "https://www.bilibili.com/video/BV1xxxxxxxxx"

# 复用本地 raw/,跳过网络阶段
python app.py --from-cache BV1xxxxxxxxx
```

二者**互斥**(`app.py:25-26`),同时给或同时不给都会报错。

可调参数(`app.py:12-18`):

| 参数 | 默认 | 说明 |
|---|---|---|
| `--output-dir` | `data/outputs` | 输出根目录 |
| `--videos-dir` | `data/videos` | 视频下载目录 |
| `--segment-seconds` | `90` | 分段时间窗(秒) |
| `--llm-provider` | `openai` | `openai` / `anthropic` / `minimax` |
| `--cookies` | `None` | B 站 cookie 字符串 |
| `--browser` | `None` | 从浏览器读 cookie:brave/chrome/edge/firefox/safari/chromium/opera/vivaldi |
| `--quality` | `best` | 视频清晰度:`best` / `low`(low 省带宽) |

## 3. 两条入口路径

### 3.1 完整跑 `run(url, config)`

`podframe/pipeline.py:34-72`。6 个阶段严格串行,前一阶段失败立即抛。

### 3.2 复用缓存 `run_from_cache(bvid, config)`

`podframe/pipeline.py:75-97`。适用场景:**只调 prompt 模板 / 分段窗口 / 渲染样式**,不想重抓字幕和重下视频。

跳过:`bilibili.resolve_video`、网络字幕抓取、`downloader.download_video`。

复用判定:
- 从 `data/outputs/<bvid>/raw/metadata.json` 读 `Video`
- 从 `data/outputs/<bvid>/raw/subtitle.json` 读 `transcript`
- 关键帧走 `_attach_or_extract_frames`(`pipeline.py:110-122`):如果 `frames/` 下文件名集合 ⊇ 当前 segments 期望集合,直接复用;否则回退到 ffmpeg 抽帧。
- LLM 和 render 阶段与完整路径完全相同,没有"读已生成 JSON 跳过 LLM"的开关。

## 4. 完整路径 6 阶段

对应代码顺序 `pipeline.py:40-70`。

### 阶段 1:解析视频元数据

`bilibili.resolve_video(url)` → `Video(bvid, aid, cid, title, duration, cover, source="bilibili")`

落盘:`data/outputs/<bvid>/raw/metadata.json`(`pipeline.py:43-55`)。

### 阶段 2:抓官方字幕

`subtitle.fetch_official_subtitle(video, ..., cookies, browser)` → `list[TranscriptItem]`。

落盘:`data/outputs/<bvid>/raw/subtitle.json`。

**硬约束**:无官方字幕直接抛 `NoOfficialSubtitleError`,不进入 ASR、不下载音频——这是 v0.1 的明确范围限制(对应 `podframe_v01_cli_scope` 记忆)。

### 阶段 3:固定窗口切片段

`segmenter.split_transcript(video, transcript, segment_seconds=90)` → `list[Segment]`。

切片规则(`segmenter.py:20-39`):
- 从 `t=0` 起,每 `segment_seconds` 秒切一刀,最后一片可能不足窗口
- id 格式 `seg_001 / seg_002 / ...`(三位零填充)
- 字幕入选条件 `item.end > start and item.start < end`——**任意重叠就纳入**,所以 segment 边界处可能跨片重复 1~2 秒字幕
- `transcript = "".join(window_texts)`——直接拼接,无句读、无空格,长 segment 读起来是连续中文
- `bilibili_jump_url = f"https://www.bilibili.com/video/{bvid}?t={int(start)}"`

切完后,每个 segment 的 `title / summary / keywords / frame / image_prompt` 都还是空/默认值,等后续阶段填充。

### 阶段 4:下载视频 + 抽关键帧

`downloader.download_video(video, videos_dir, cookies, quality)` → `Path`(`videos_dir/<bvid>.mp4`)。

`frame_extractor.extract_frames(video_path, segments, frames_dir)` → 写 `frames/seg_xxx_<start>s.jpg`,并把相对路径 `frames/<name>.jpg` 写回 `segment.frame`(`pipeline.py:63`)。

抽帧时刻由 `frame_extractor` 决定(见 `Docs/PodFrame_v0.1_产品Spec.md` §9.8),不是 segment 起点。

### 阶段 5:LLM 生成内容

`prompt_generator.generate_segment_content(video, segments, provider=...)`(`pipeline.py:64`)。

**每个 segment 调一次 LLM**——N 个 segment 串行 N 次请求。prompt 结构与字段要求见 `Docs/PodFrame_v0.1_产品Spec.md` §9.9。

各 provider 实际行为(`prompt_generator.py:122-192`):

| Provider | 调用入口 | 消息结构 | 是否用 tool_use | 重试 |
|---|---|---|---|---|
| `openai` | `_call_openai` (L122) | `chat.completions.create`,单条 `user`,`temperature=0.2` | 否,直接解析文本 JSON | 解析失败时由 `_call_with_retry` 重试 3 次 |
| `anthropic` | `_call_anthropic` → `_messages_create_tooled` (L185) | `messages.create`,`tools=[emit_segment]`,`tool_choice` 强制 tool,`max_tokens=2000` | 是,工具名 `emit_segment` | 同上 |
| `minimax` | `_call_minimax` → `_messages_create_tooled` | 同 anthropic,base_url 默认 `https://api.minimaxi.com/anthropic`,模型 `MiniMax-M3` | 是 | 同上 |

注意:
- **没有 system 消息**,所有指令都在 user prompt 里。
- `max_tokens=2000` 写死,`temperature` 仅 OpenAI 显式设为 `0.2`。
- 重试**不追加修正提示**,只在原 prompt 上重试 3 次。
- `_extract_payload` 优先取 `tool_use.input`,回退到 JSON 文本——所以即使 `minimax` 的 tool_use 失败,文本路径也能兜底。

### 阶段 6:写产物

- `storage.write_result_json(result, paths.result_json)` → `data/outputs/<bvid>/result.json`
- `renderer.render_html(result, "templates/board.html.j2", paths.index_html)` → `data/outputs/<bvid>/index.html`

模板固定写死为 `templates/board.html.j2`,目前没有 `--template` 之类的可选项。

## 5. 输出目录结构

```
data/outputs/<bvid>/
├── index.html          # 本地看板,Jinja2 渲染,浏览器直接打开
├── result.json         # 核心结构化产物,含 video + transcript + segments
├── frames/
│   ├── seg_001_0s.jpg
│   ├── seg_002_90s.jpg
│   └── ...
└── raw/
    ├── metadata.json   # 阶段 1 落盘
    └── subtitle.json   # 阶段 2 落盘

data/videos/
└── <bvid>.mp4          # 阶段 4 落盘,所有抽帧的源头
```

`raw/` 下的两个文件是 `run_from_cache` 的**复用前提**——任何一份缺失都会让缓存路径直接失败。

## 6. 运行时特征与已知的"非功能"行为

读源码时容易踩到的几个点:

1. **完全串行**——LLM 是 N 次顺序请求,视频下载和字幕抓取彼此独立但没并发执行。视频越长,等待时间近似线性增长。
2. **没有断点续跑**——任何中间阶段失败,`raw/` 之前的产物还在,但 `result.json` 不会被写。靠 `run_from_cache` 手动重连。
3. **没有 token 预算控制**——`max_tokens=2000` 写死在 Anthropic/MiniMax 分支。
4. **没有提示模板版本管理**——`build_prompt` 字符串直接拼装,改 prompt 只能改源码 + 重跑 LLM 阶段。
5. **LLM 输出校验薄弱**——`parse_image_prompt` 只校验 7 个字段**存在性**,不校验内容长度、不校验语言(`image_prompt` 应为英文,`title/summary/keywords` 应为中文,只在 prompt 里口头要求,代码不强制)。
6. **字幕"是否官方"是硬门槛**——v0.1 不会回退到 ASR,失败信息见 `subtitle.py`。
7. **抽帧时间由 `frame_extractor` 决定**——不是 segment 起点。`Docs/PodFrame_v0.1_产品Spec.md` §9.8 给出的是 `start + min(5, duration * 0.2)`,实际以 `frame_extractor.py` 源码为准。
8. **segment transcript 是无分隔拼接**——`"".join` 直出,长窗口里读起来没有断句,这是当前实现的实际行为,不是 bug(虽然读起来累)。

## 7. 调 prompt / 改分段的推荐工作流

1. 跑一次完整路径,确认 `data/outputs/<bvid>/raw/` 和 `frames/` 齐全。
2. 后续迭代只跑:
   ```bash
   python app.py --from-cache <bvid> --llm-provider minimax --segment-seconds 60
   ```
   跳过网络阶段,只重跑 segmenter → 帧复用判定 → LLM → render。
3. 改帧规则或视频源(比如换 B 站抽帧逻辑)时,需要先 `rm -rf data/outputs/<bvid>/frames`,让 `_attach_or_extract_frames` 回退到 ffmpeg 抽帧。

## 8. 失败时怎么定位

按阶段对应模块去查:

| 失败现象 | 阶段 | 看哪个文件 |
|---|---|---|
| URL 解析失败 / 拿不到 bvid | 1 | `podframe/bilibili.py` |
| `NoOfficialSubtitleError` | 2 | `podframe/subtitle.py` |
| segments 数量异常 | 3 | `podframe/segmenter.py` |
| 抽帧缺失 / ffmpeg 报错 | 4 | `podframe/downloader.py`、`podframe/frame_extractor.py` |
| `LLMGenerationError` / JSON 解析失败 | 5 | `podframe/prompt_generator.py` |
| 模板渲染报错 | 6 | `podframe/renderer.py`、`templates/board.html.j2` |

`raw/metadata.json` 和 `raw/subtitle.json` 是阶段 1/2 的快照,任何"网络变了"或"返回结构变了"的怀疑,先看这两份。
