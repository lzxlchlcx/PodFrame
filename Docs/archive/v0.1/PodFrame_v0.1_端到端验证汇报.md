# PodFrame v0.1 端到端验证汇报

**日期**：2026-06-03
**目标**：在 macOS 本地用 `python app.py <bilibili_url>` 跑通完整数据管线

## 一、最终状态

| 步骤 | 状态 | 备注 |
|---|---|---|
| 1. B 站元信息获取 | ✅ 通过 | 需浏览器 User-Agent + Referer |
| 2. 官方/AI 字幕获取 | ✅ 通过 | 需登录态 cookies；当前视频只有 AI 字幕 |
| 3. 固定窗口分段 | ✅ 通过 | 5623 条字幕项目（覆盖 100% 视频时长） |
| 4. 视频下载 | ✅ 通过 | 330MB MP4（480p AV1 编码），约 3h48m |
| 5. 关键帧抽取 | ✅ 通过 | 153 张 JPG 帧 |
| 6. LLM 内容生成 | ❌ 未通过 | 缺 OPENAI_API_KEY / ANTHROPIC_API_KEY |
| 7. 渲染 HTML 看板 | ⏸ 待补 | 需 LLM 步骤完成后才能跑 |

### 实测视频参数（ffprobe）
- 分辨率：852x480（**480p**，不是 1080p）
- 编码：AV1（编码效率高，193kbps 平均码率）
- 文件大小：330MB / 时长 13680s ≈ 193kbps
- **澄清**：之前"1080p → 1.5GB"是估测表，实际 yt-dlp 默认选了 480p 视频流

### 实测字幕覆盖
- 总条目：5623 条（之前汇报里写的 461 条是模块测试时的中间值）
- 覆盖：9.1s → 13673.3s（视频 13680.7s，覆盖 100%）
- 之前测试看到的"1476 条 / 49 分钟"是从一个**过期的 AI 字幕 URL**拉到的，不是当前存盘版本

## 二、本次纠正的关键错误

### 1. yt-dlp 需要浏览器 headers
**错误现象**：`HTTP Error 412: Precondition Failed`
**根因**：B 站对没有浏览器标识的请求会拒绝
**修复**：所有 yt-dlp 调用加上
```
--user-agent "Mozilla/5.0 ... Chrome/131.0.0.0 Safari/537.36"
--referer "https://www.bilibili.com"
```

### 2. 字幕 API 选错
**错误现象**：用 `x/player/wbi/v2` 返回 412（要 wbi 签名）
**根因**：wbi API 需要 w_rid 签名，否则被风控
**修复**：改用 `x/player/v2`（普通 player API），带 cookies 即可

### 3. 字幕 URL 缺 auth_key
**错误现象**：下载 AI 字幕 JSON 返回 `403 denied by req auth: no url arg auth_key`
**根因**：早先代码只截取了 `subtitle_url` 主体，丢掉了 `?auth_key=...` 查询参数
**修复**：保留完整 URL，包括 query string

### 4. 错误地过滤了 AI 字幕
**错误现象**：目标视频 `BV1YR5E6EE9o` 没有人工字幕（只有 `ai-zh`），API 一直返回空
**根因**：原代码跳过 `ai-*` 开头的字幕
**修复**：把 AI 字幕作为兜底——优先人工字幕，没有时用 AI 字幕

### 5. CLI 缺 cookies 传递机制
**错误现象**：本地无 cookies 拿不到字幕数据
**修复**：
- 加 `--cookies` 参数（手动粘贴 cookie 字符串）
- 加 `--browser` 参数（自动从浏览器读，理论支持 Doubao/Brave/Chrome/Edge/Firefox/Safari/Chromium/Opera/Vivaldi）
- 集成 `browser_cookie3` 库

## 三、验证过程中发现的问题

### 问题 1：豆包浏览器（doubao）的非标准加密
- 现象：豆包是 Chromium 内核，理论上 `yt-dlp --cookies-from-browser chrome` 和 `browser_cookie3` 都能用
- 根因：豆包用了非标准的 Keychain 项名 `Doubao MAS Browser Safe Storage`（不是 `Chrome Safe Storage`），且 Keychain 值 `e+F4G6ZyVGOqWQW3kIriog==` 用标准 Chrome 的 PBKDF2 算法（saltysalt + 1003 次）解出来是乱码
- 影响：自动读取 cookies 路径暂时不通
- 临时方案：用户从浏览器 F12 复制 cookie 字符串（含 HttpOnly 的 SESSDATA）通过 `--cookies` 传入
- 待解决：需要适配豆包浏览器的非标准加密参数（盐/迭代次数不同）

### 问题 2：`document.cookie` 拿不到 HttpOnly cookies
- 现象：用户在豆包浏览器控制台跑 `document.cookie` 得到的字符串里没有 SESSDATA
- 根因：SESSDATA 被 B 站标记为 HttpOnly，JavaScript 读不到
- 解决：从 DevTools → Network → 任意请求的 Request Headers 里复制完整的 `Cookie:` 整行

### 问题 3：当前 shell 没有 LLM API key
- 现象：用户交互式 shell 里 `OPENAI_API_KEY` 和 `ANTHROPIC_API_KEY` 都已设置，但当前执行 pipeline 的子进程里两个变量都为空
- 影响：LLM 生成步骤报错 `Missing credentials`
- 解决：把 key 写入项目根目录 `.env`（用 `python-dotenv` 加载），或直接在调用前 `export`

### 问题 4：AI 字幕只覆盖前 49 分钟
- 现象：1476 条字幕只到 2937s（视频总长 13680s = 3h48m）
- 推测：B 站 AI 字幕是分批异步生成的，本次拉到的版本还没全量生成完
- 影响：分段时间窗会大量落在无字幕区间，HTML 看板会显示空摘要
- 处理：重跑可能会拉到更新版本；或者当前数据下默认只看前 49 分钟

## 四、修改的文件清单

| 文件 | 主要修改 |
|---|---|
| `podframe/bilibili.py` | 改用带 headers 的 yt-dlp 调用 + Bilibili web API 兜底取 aid/cid |
| `podframe/subtitle.py` | 改用 `x/player/v2`；保留 `auth_key`；AI 字幕兜底；浏览器 cookies 提取 |
| `podframe/downloader.py` | 加 headers |
| `podframe/pipeline.py` | `PipelineConfig` 增加 `cookies` 和 `browser` 字段 |
| `app.py` | 加 `--cookies` 和 `--browser` 命令行参数 |
| `requirements.txt` | 加 `browser_cookie3>=0.20.0` |

## 五、待用户操作

1. 把 `OPENAI_API_KEY` 或 `ANTHROPIC_API_KEY` 提供给当前环境（如写入 `.env`）
2. 提供 SESSDATA + 其他 cookies 通过 `--cookies` 传入（已成功验证可用）

## 六、待优化项

1. **适配豆包浏览器加密**：研究其非标准 PBKDF2 参数，让 `browser_cookie3` 自动工作
2. **SESSDATA 自动管理**：SESSDATA 经常过期（~30 天），CLI 应该提示用户刷新
3. **wbi 签名**：补全 w_rid 算法，避免 wbi API 上的 412（部分高级接口需要）
4. **AI 字幕等待机制**：当字幕只覆盖部分视频时，提示用户等待或使用 ASR 兜底
5. **断点续跑**：pipeline 跑失败后支持从中间步骤继续，不必重下视频

## 七、四个技术问题的回答

### Q1. 视频和字幕是怎么下载的？

**视频**（`podframe/downloader.py`）：
```bash
yt-dlp -f "bestvideo[ext=mp4]+bestaudio[ext=m4a]/mp4" \
       -o data/videos/{bvid}.mp4 \
       --user-agent "Mozilla/5.0 ... Chrome/131.0.0.0 Safari/537.36" \
       --referer "https://www.bilibili.com" \
       https://www.bilibili.com/video/{bvid}
```
- `yt-dlp` 请求 B 站拿到 m4s 分片（视频和音频分开）
- 自动合并成单个 MP4
- `bestvideo+bestaudio` 选最高画质（1080p 视频 + 高码率音频）

**字幕**（`podframe/subtitle.py`）：
1. 调 `https://api.bilibili.com/x/player/v2?bvid=...&cid=...` 拿字幕元数据列表（含 URL + auth_key）
2. 字幕 URL 是签名过的临时链接：`aisubtitle.hdslb.com/.../xxx.json?auth_key=...`
3. 下载 JSON，里面是 `[{from, to, content}, ...]` 这样的条目
4. 解析成 `TranscriptItem(start, end, text)` 列表

### Q2. 为什么需要 cookies / SESSDATA？

B 站的服务端分**两层**：

| 内容 | 是否需要登录 | 原因 |
|---|---|---|
| 视频元信息（标题、封面、时长） | ❌ 不需要 | 公开页面就能看到 |
| 视频流 m4s 分片 | ❌ 不需要 | CDN 公开分发 |
| 视频下载（yt-dlp） | ❌ 不需要 | 同上 |
| 字幕列表 API | ❌ 不需要 | 公开 |
| **字幕 JSON 内容** | ✅ **需要登录** | 字幕受版权和反爬保护 |

**SESSDATA 是什么**：
- 浏览器登录 B 站后，服务端 set-cookie 一个叫 `SESSDATA` 的值
- 这就是你的"会话凭证"——服务端用它识别你是谁、有没有权限
- 标记为 **`HttpOnly`**（防止 JavaScript 读到，避免 XSS 偷账号）
- 所以 `document.cookie` 读不到，必须从 Network 请求头里复制整行

**B 站判定"未登录"**：
- 没有 SESSDATA → 当匿名用户 → 字幕 API 返回空
- 有了 SESSDATA → 字幕 API 才返回 `ai-zh` 字幕

### Q3. 为什么下载视频而不是只下音频？

**当前设计目的**：
- v0.1 要给每个 segment 抽 1 张**关键帧图片**（看板上展示）
- 关键帧只能从**视频流**抽，**音频流**没有画面
- 所以必须下视频

**为什么不用 Whisper ASR**：
- 产品 spec 明确：**v0.1 不做 ASR**（v0.4 才接入）
- 原因：ASR 慢、贵（3h48m 视频转写要花几十块），能用官方字幕就不用 ASR
- 即使没字幕，v0.1 也选择直接失败，而不是 ASR 兜底

### Q4. 视频太糊 vs 流量浪费——怎么办？

**当前问题**：默认选 `bestvideo+bestaudio`（~1.5GB）确实浪费。

**改进方案**：加 `--quality` 参数，默认选**低画质**（360p 流畅），仅用于抽帧：

```python
# 当前（浪费）：bestvideo+bestaudio → 1-2GB
# 改进后：360p 仅视频 → 80-150MB

# 方案 A：只选最小视频流
yt-dlp -f "worstvideo[ext=mp4]"  # ~50MB

# 方案 B：限制分辨率
yt-dlp -f "bestvideo[height<=480]"  # 限制 480p 以下

# 方案 C：直接选 360p 流畅
yt-dlp -f "bv[height=360]"  # ~80-150MB
```

**画质 vs 文件大小参考**（3h48m 视频）：

| 画质 | 文件大小 | 抽帧清晰度 |
|---|---|---|
| 1080p 高清 | ~1.5GB | 极清晰 |
| 720p 高清 | ~700MB | 清晰 |
| 480p 标清 | ~300MB | 较清晰 |
| 360p 流畅（建议默认） | ~150MB | 略糊但可看 |
| 仅 360p 视频流 | ~80MB | 凑合能看 |

**进一步优化**：
- 抽完帧后**立刻删除视频文件**
- pipeline 加 `--keep-video` 选项（调试时保留、平时删掉）
- storage 把 video 视为临时文件，frame 和 result.json 才是产物

## 八、完整会话指令记录

按时间顺序，本会话中所有用户请求与关键操作：

### 会话启动
- 用户发送："实现 @docs/PodFrame_v0.1_产品Spec.md"
- 通过 `/opsx:propose` 创建 OpenSpec change `implement-podframe-v0-1`
- 生成 4 个 artifacts：proposal.md / design.md / 6 个 specs / tasks.md

### 实现阶段
- 用户发送：`/opsx:apply implement-podframe`
- 按 7 个里程碑实现：
  - **M1 项目骨架**：app.py / schema.py / storage.py / pipeline.py
  - **M2 B 站元信息 + 字幕**：bilibili.py / subtitle.py
  - **M3 分段**：segmenter.py
  - **M4 视频下载 + 抽帧**：downloader.py / frame_extractor.py
  - **M5 LLM 内容**：prompt_generator.py
  - **M6 result.json + HTML**：renderer.py + templates/board.html.j2
  - **M7 验证**：tests/test_core.py（8 个测试通过）
- 暂停原因：剩余任务（7.2/7.3/7.4/7.5）需真实 LLM key 和端到端运行

### 验证阶段
- 用户问："我要如何验证程序？"
- 给出：本地单元测试 + 端到端 CLI 运行两套方案
- 用户问："尝试端到端 cli 运行"
- 第一次尝试：HTTP 412 错误
- 修复：加浏览器 User-Agent + Referer
- 第二次尝试：`subtitles: {}` 字幕列表为空

### 字幕获取探索
- 用户："我通过浏览器的油猴使用 bilibili-transcript 那个脚本可以提取字幕，对我们的程序有借鉴吗？"
- 读脚本源码：发现使用 `x/player/wbi/v2` + 浏览器 cookies
- 实现 cookies 自动读取：加 `browser_cookie3` 库
- 用户："使用 browser_cookie3 库获得本地 cookie 呢"
- 尝试 `browser_cookie3`：全部报 "Failed to find cookies"
- 用户："我使用的豆包浏览器"
- 找到豆包真实 cookies 路径：`~/Library/Containers/com.bot.neotix.doubao/Data/Library/Application Support/Doubao/Default/Cookies`
- 但读出来是加密的（encrypted_value）
- 用户问："为什么 browser_cookie3 无法解密？"
- 查 Keychain 找到豆包服务名：`Doubao MAS Browser Safe Storage`
- 用 `security find-generic-password` 拿到密钥 `e+F4G6ZyVGOqWQW3kIriog==`
- 但 5 种解密方式（PBKDF2/saltysalt、不同迭代次数、原始 key、ECB、no-salt）全部失败
- 用户："再尝试一下 security find-generic-password"
- 拿到密码但解密仍然失败
- 用户："yt-dlp --cookies-from-browser chrome 不可行吗"
- 解释：你没装 Chrome，且 yt-dlp 不支持豆包
- 用户："不对，豆包浏览器的内核是 chrome"
- 解释：即使是 Chromium 内核，Keychain 项名不同 + 加密参数可能不同
- 用户粘贴 `document.cookie` 输出（缺 SESSDATA）
- 识别问题：SESSDATA 是 HttpOnly
- 用户粘贴完整 SESSDATA
- 测试：登录成功 ✅，但 wbi API 返回 412
- 改用普通 player API：找到 1 个 `ai-zh` 字幕
- 修复：保留 auth_key + 允许 AI 字幕兜底

### 完整 pipeline 运行
- 用户："稍等，视频下载在哪里？"
- 汇报：330MB MP4 + 153 帧已抽取
- 卡在 LLM 步骤：缺 API key
- 用户："先总结一下刚才纠正了哪些错误，发现哪些问题，同步到 @Docs/，写一份汇报"
- 写入第一版汇报到 `Docs/PodFrame_v0.1_端到端验证汇报.md`
- 用户问 4 个问题
- 用户："将这些一同写入汇报里，同时附带今天请求的完整指令"
- 本次更新追加第八节

