<div align="center">
  <img src="assets/podframe.png" alt="PodFrame Logo" width="180" />
</div>

# PodFrame

你有没有遇到过这种情况：一个 3 小时的播客，人人都说"干货很多"，但你就是没时间看完。

收藏了等于学了，书签落灰，遇到相关话题只能回忆"好像在哪期播客里提过"。

**PodFrame 做的事很简单**——把一个 B 站长视频变成一份可浏览的图文看板。每段内容有标题、摘要、关键帧、核心概念，点击时间戳直接跳回原视频对应位置。

不再需要反复拖进度条找某个片段，也不需要看完整个视频才知道讲了什么。

<img src="assets/example.png" alt="看板示例" style="border: 1px solid #d0d7de; border-radius: 6px;" />

更多示例：

<img src="assets/example2.png" alt="访谈类视频看板" style="border: 1px solid #d0d7de; border-radius: 6px;" />
<img src="assets/example3.png" alt="技术分享类视频看板" style="border: 1px solid #d0d7de; border-radius: 6px;" />

**每一段都包含**标题、时间戳、摘要、关键帧、核心概念解读与 AI 绘图 prompt：

<img src="assets/concept.jpg" alt="核心概念卡" style="border: 1px solid #d0d7de; border-radius: 6px;" />

## ✨ 特性

- 🎬 一条命令，B 站长视频 → 图文看板
- 🧠 LLM 语义分段，按话题自动切分
- 📝 每段生成标题、摘要、核心概念、AI 绘图 prompt
- 🖼️ 自动抽取关键帧，HTML 自包含无需外部资源
- ⏱️ 实时进度条，视频下载显示预估剩余时间
- 🔄 支持 4 种 LLM 提供方（DeepSeek / OpenAI / Anthropic / MiniMax）
- 🍪 自动读取浏览器 Cookie，支持豆包/Chrome/Edge/Firefox 等

## 🚀 快速开始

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

## 📂 输出结构

```
data/outputs/<bvid>_<title>/
├── index.html              # 自包含 HTML 看板
├── result.json             # 结构化产物
├── segments_plan.json      # 分段规划快照
├── segments_content.json   # LLM 内容快照
├── frames/                 # 关键帧图片
└── raw/                    # 原始数据（metadata + subtitle + transcript）
```

## 📄 文档

| 文档 | 说明 |
|---|---|
| [产品 Spec](Docs/PodFrame_v0.1_产品Spec.md) | 产品定义、数据结构、模块规格、验收清单 |
| [运行指南](Docs/PodFrame_v0.1_运行指南.md) | 端到端流程、步骤详解、故障定位 |
| [项目知识](Docs/项目知识.md) | B 站 API、Cookie 机制、yt-dlp、ffmpeg 等技术参考 |

## 📋 TODO

- [ ] 接入 ASR，支持无字幕视频的语音识别
- [ ] 优化 HTML 看板，支持多级目录导航
- [ ] 同步本地 Obsidian 仓库
- [ ] 接入 AI 生图工具，生成概念配图
- [ ] Chrome 插件侧边栏，B 站页面内一键分析
- [ ] 分享长图、网页发布、Markdown 导出
- [ ] 接入 Agent 功能，自动化多视频处理
- [ ] 发布 Claude Code 插件

## 📌 引用

如果这个项目对你有帮助，欢迎 Star 或引用：

```bibtex
@misc{podframe,
  title={PodFrame},
  author={莲子心},
  year={2026},
  url={https://github.com/lzxlchlcx/PodFrame}
}
```

## 📜 License

[MIT](LICENSE)
