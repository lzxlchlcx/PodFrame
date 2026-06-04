# PodFrame

将 B 站长视频自动转化为带时间戳、摘要、核心概念和 AI 绘图 prompt 的视觉化看板。

## 当前版本：v0.1 本地 CLI Demo

输入一个 B 站视频链接，输出：

- 结构化 JSON（`result.json`）
- 自包含 HTML 看板（`index.html`，帧 base64 内联，双击即可打开）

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

### 3. 配置 B 站 Cookies

字幕获取需要登录态。三种方式（任选其一）：

```bash
# 方式 1：手动粘贴（从浏览器 DevTools → Network → 复制 Cookie 整行）
python app.py "<url>" --cookies "SESSDATA=xxx; buvid3=yyy; ..."

# 方式 2：自动从浏览器读取
python app.py "<url>" --browser doubao   # 支持 doubao/chrome/brave/edge/firefox/safari 等

# 方式 3：cookie 文件
python app.py "<url>" --cookie-file cookies.txt
```

### 4. 运行

```bash
# 完整运行
python app.py "https://www.bilibili.com/video/BV1YR5E6EE9o"

# 指定 LLM provider
python app.py "https://www.bilibili.com/video/BV1YR5E6EE9o" --llm-provider deepseek

# 缓存重跑（跳过网络阶段，复用已下载的字幕/视频）
python app.py --from-cache BV1YR5E6EE9o
```

### CLI 参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `url` | — | B 站视频 URL（与 `--from-cache` 二选一） |
| `--from-cache BVID` | — | 复用缓存重跑 |
| `--llm-provider` | `openai` | `openai` / `anthropic` / `minimax` / `deepseek` |
| `--segment-seconds` | `90` | 固定窗口分段大小（秒） |
| `--quality` | `best` | 视频画质：`best` / `low` |
| `--cookies` | — | 手动 cookie 字符串 |
| `--browser` | — | 浏览器名称，自动读取 cookie |
| `--cookie-file` | `SESSDATA=` | cookie 文件路径 |
| `--output-dir` | `data/outputs` | 输出根目录 |
| `--videos-dir` | `data/videos` | 视频下载目录 |

## 输出结构

```
data/outputs/<bvid>/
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

## 版本路线

- **v0.1** — 本地 CLI Demo（当前版本）
- **v0.2** — 优化看板和交互体验
- **v0.3** — Chrome 插件侧边栏
- **v0.4** — 接入 ASR 支持无字幕视频
- **v0.5** — 接入真实 AI 生图
- **v0.6** — 分享长图、网页发布、Markdown 导出
