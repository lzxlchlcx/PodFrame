# PodFrame

将 B 站长视频自动转化为带时间戳、摘要、核心概念和 AI 绘图 prompt 的视觉化看板。

## 当前版本：v0.1 本地 CLI Demo

输入一个 B 站视频链接，输出：

- 结构化 JSON（`result.json`）
- 自包含 HTML 看板（`index.html`，帧 base64 内联，双击即可打开）

![看板示例](assets/example.png)

### 核心流程

```
B 站视频 URL
  → 视频元信息 + 字幕
  → 语义分段（LLM），失败回退固定窗口
  → 关键帧抽取
  → 每段 LLM 生成标题/摘要/核心概念/绘图 prompt
  → 全局摘要 + 关键词
  → result.json + index.html
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
brew install ffmpeg yt-dlp  # macOS
```

### 2. 配置 API Key

选择一个 LLM 提供方，设置对应环境变量（写入 `.env` 或直接 export）：

| Provider | 环境变量 | 默认模型 |
|---|---|---|
| OpenAI | `OPENAI_API_KEY` | `gpt-4o-mini` |
| Anthropic | `ANTHROPIC_API_KEY` | `claude-sonnet-4-20250514` |
| MiniMax | `MINIMAX_API_KEY` | `MiniMax-M3` |
| DeepSeek | `DEEPSEEK_API_KEY` | `deepseek-v4-flash` |

### 3. 运行

B 站字幕需要登录态 cookies，通过以下任一方式提供：

```bash
# 方式 1：从浏览器自动读取（推荐）
python app.py "https://www.bilibili.com/video/BVxxxx" \
  --llm-provider deepseek \
  --browser doubao

# 方式 2：手动粘贴 cookie（从浏览器 DevTools → Network → 复制 Cookie 整行）
python app.py "https://www.bilibili.com/video/BVxxxx" \
  --llm-provider deepseek \
  --cookies "SESSDATA=xxx; buvid3=yyy; ..."

# 方式 3：指定 cookie 文件
python app.py "https://www.bilibili.com/video/BVxxxx" \
  --llm-provider deepseek \
  --cookie-file cookies.txt
```

支持的浏览器：`doubao` / `chrome` / `brave` / `edge` / `firefox` / `safari` / `chromium` / `opera` / `vivaldi` / `zspace`

其他常用命令：

```bash
# 缓存重跑（跳过网络阶段，复用已下载的字幕和视频）
python app.py --from-cache BVxxxx --llm-provider deepseek

# 调整分段窗口（仅在回退到固定窗口时生效）
python app.py "https://www.bilibili.com/video/BVxxxx" \
  --llm-provider deepseek \
  --browser doubao \
  --segment-seconds 600

# 下载高清视频（默认 low，抽帧够用）
python app.py "https://www.bilibili.com/video/BVxxxx" \
  --llm-provider deepseek \
  --browser doubao \
  --quality best
```

### CLI 参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `url` | — | B 站视频 URL（与 `--from-cache` 二选一） |
| `--from-cache BVID` | — | 复用缓存重跑 |
| `--llm-provider` | `openai` | `openai` / `anthropic` / `minimax` / `deepseek` |
| `--segment-seconds` | `90` | 固定窗口分段大小（秒） |
| `--quality` | `low` | 视频画质：`low`（默认，省带宽） / `best` |
| `--cookies` | — | 手动 cookie 字符串 |
| `--browser` | — | 浏览器名称，自动读取 cookie |
| `--cookie-file` | `SESSDATA=` | cookie 文件路径 |
| `--output-dir` | `data/outputs` | 输出根目录 |
| `--videos-dir` | `data/videos` | 视频下载目录 |

## 输出结构

```
data/outputs/<bvid>_<title>/
├── index.html              # 自包含 HTML 看板
├── result.json             # 结构化产物
├── segments_plan.json      # 分段规划快照
├── segments_content.json   # LLM 内容快照
├── frames/                 # 关键帧图片
└── raw/                    # 原始数据（metadata + subtitle + transcript）
```

## 项目结构

```
app.py                         # CLI 入口
podframe/
  pipeline.py                  # 流程编排（run / run_from_cache）
  schema.py                    # 数据结构定义
  bilibili.py                  # B 站视频元信息解析
  subtitle.py                  # 字幕获取（yt-dlp + cookie 管理）
  downloader.py                # 视频下载
  segmenter.py                 # 固定窗口分段
  frame_extractor.py           # 关键帧抽取
  prompt_generator.py          # LLM 内容生成（段级 + 全局 + 语义分段）
  renderer.py                  # HTML 渲染（base64 内联）
  storage.py                   # 文件存储管理
templates/
  board.html.j2                # 看板 HTML 模板
tests/
  test_core.py                 # 单元测试
```

## 技术栈

- **Python 3** + Pydantic（数据模型）
- **yt-dlp**（视频信息 + 字幕 + 视频下载）
- **ffmpeg**（关键帧抽取）
- **Jinja2**（HTML 渲染）
- **OpenAI / Anthropic / DeepSeek SDK**（LLM 调用）

## 文档

| 文档 | 说明 |
|---|---|
| [产品 Spec](Docs/PodFrame_v0.1_产品Spec.md) | 产品定义、数据结构、模块规格、验收清单 |
| [运行指南](Docs/PodFrame_v0.1_运行指南.md) | 端到端流程、步骤详解、故障定位 |
| [项目知识](Docs/项目知识.md) | B 站 API、Cookie 机制、yt-dlp、ffmpeg 等技术参考 |
| [v0.2 规划](Docs/PodFrame_v0.2_层级目录结构.md) | v0.2 目录结构规划 |

## TODO

- [ ] 接入 ASR，支持无字幕视频的语音识别
- [ ] 优化 HTML 看板，支持多级目录导航
- [ ] 同步本地obsidian仓库
- [ ] 接入 AI 生图工具，生成概念配图
- [ ] Chrome 插件侧边栏，B 站页面内一键分析
- [ ] 分享长图、网页发布、Markdown 导出
- [ ] 接入 Agent 功能，自动化多视频处理
- [ ] 发布 Claude Code 插件
