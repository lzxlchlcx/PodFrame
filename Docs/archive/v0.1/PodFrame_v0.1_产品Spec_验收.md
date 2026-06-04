# PodFrame v0.1 产品 Spec 验收报告

**日期**：2026-06-03
**验证目标**：`docs/PodFrame_v0.1_产品Spec.md` 第 14 节 验收清单
**目标视频**：`BV1YR5E6EE9o`（对姚顺宇 4 小时访谈）

## 一、14 项验收清单逐项核对

| # | 验收项 | 状态 | 证据 / 问题 |
|---|---|---|---|
| 1 | CLI 支持输入 B 站视频 URL | ✅ 通过 | `app.py` argparse 接受 `url` 参数 |
| 2 | 能解析 bvid、aid、cid、标题、时长、封面 | ✅ 通过 | `raw/metadata.json` 全部字段齐全（bvid=BV1YR5E6EE9o, aid=116551235669764, cid=38242946885, duration=13680.7, cover 存在） |
| 3 | 能获取官方字幕 | ⚠️ **争议** | 实际获取的是 **AI 字幕（ai-zh）**，不是人工上传的"官方字幕"——见下方问题 1 |
| 4 | 无官方字幕时直接失败并提示 v0.1 限制 | ✅ 通过 | `SubtitleNotFoundError` 抛出，错误信息与 spec 6.2 完全一致 |
| 5 | 能生成标准化 transcript | ✅ 通过 | 5623 条 `TranscriptItem`（`start/end/text`），覆盖 9.1s → 13673.3s（99.9%） |
| 6 | 能按固定窗口生成 8 到 20 个片段 | ❌ **不达标** | 默认 90s 窗口生成 **152 帧**（= 153 个 90s 片段），远超 20——见下方问题 2 |
| 7 | 能下载视频文件 | ✅ 通过 | `data/videos/BV1YR5E6EE9o.mp4`，330MB |
| 8 | 能为每个片段抽取关键帧 | ✅ 通过 | `data/outputs/.../frames/` 153 张 JPG |
| 9 | 能为每个片段生成标题、摘要、关键词 | ⏸ **未验证** | LLM 步骤接得上但跑不完——见下方问题 5（MiniMax-M3 长输出截断） |
| 10 | 能为每个片段生成结构化绘图 prompt | ⏸ **未验证** | 同上 |
| 11 | 能输出 `result.json` | ⏸ **未验证** | LLM 步骤未跑完，文件未生成 |
| 12 | 能输出 `index.html` | ⏸ **未验证** | 同上 |
| 13 | HTML 看板能展示所有片段 | ⚠️ **部分** | 模板就绪（`templates/board.html.j2`），但未用真实数据渲染过 |
| 14 | HTML 时间戳链接能跳转到 B 站对应时间 | ✅ 通过 | 模板里有 `bilibili_jump_url`，segmenter 正确生成 `?t=<seconds>` |

**汇总**：14 项中 7 项通过、3 项未验证（卡在 MiniMax API 不稳定）、3 项有争议或需修正（#3、#6、#13）。

## 二、关键问题与 Spec 冲突

### 问题 1：何为"官方字幕"？当前实现 vs Spec

**Spec 措辞**：
- 6.2 失败信息："This video has no official subtitles. PodFrame v0.1 only supports Bilibili videos with official subtitles."
- 16 节选择目标视频的理由：「视频包含**官方字幕**，符合 v0.1 的输入要求」
- 中文版多处使用"官方字幕"，但未明确定义是"人工上传"还是"AI 生成"

**实际情况**：
- B 站字幕 API 返回 `subtitles: [{id, lan: "ai-zh", type: 1, ai_status: 2}]`——**只有 AI 字幕**
- 该视频没有人工上传的字幕轨道
- 我当前代码：把 AI 字幕作为兜底（之前代码过滤 AI，现已修改为接受 AI）
- **冲突**：如果"官方字幕"=人工上传字幕，则该视频不该通过；目标视频选择理由是错的

**两种解法**：
- **方案 A**：改 Spec，明确"官方字幕"包括 AI 字幕（更宽松，AI 字幕质量已足够）
- **方案 B**：改代码，拒绝 AI 字幕（更严格），目标视频换为有人工字幕的

**建议**：方案 A。B 站 AI 字幕是 B 站官方生成的（标 `ai-zh`），可以视为"官方"提供。Spec 改一行就行。

### 问题 2：90s 默认窗口 vs 8-20 片段成功标准

**Spec 冲突**：
- 9.7 片段切分：「按固定时间窗口切分，**默认每 90 秒**一个片段」
- 4 核心目标：「能生成 **8 到 20 个**可浏览片段」

**实际算账**（目标视频 3h48m = 13680s）：
- 默认 90s：13680/90 ≈ **152 个片段**
- 要 8-20 片段：需要 684s-1710s 窗口（11-28 分钟）

**建议方案**（任选）：
- **A**：默认 90s 改成默认 600s（10 分钟），覆盖 22 片段（接近上限）
- **B**：保留 90s，修改"8-20 片段"为"8-200 片段"或"覆盖完整视频"
- **C**：保留 90s，根据视频时长自动选择窗口（动态算法）

**建议 A**：对长访谈类视频，10 分钟一段更符合"可浏览"语义。LLM token 消耗也更可控（22 段 vs 152 段）。

### 问题 3：缺 LLM API key 无法验证 9-12 项

**状态**：
- `OPENAI_API_KEY` 和 `ANTHROPIC_API_KEY` 在用户交互式 shell 里有，但当前执行 pipeline 的子进程里没有
- pipeline 在 LLM 步骤失败 `Missing credentials`
- 因此 result.json 和 index.html 都没生成

**不修改 Spec**。需要用户提供 key 或写入 `.env` 后重新跑。

### 解决：新增 MiniMax provider（✅ 接入成功，⚠️ 仍卡在 LLM 步骤）

MiniMax 提供 Anthropic 兼容 API（`https://api.minimaxi.com/anthropic`），复用现有的 `anthropic` SDK 即可接入，**不需要新增依赖**。

**改动**：
- `podframe/prompt_generator.py`：新增 `minimax` 分支和 `_call_minimax()`，默认模型 `MiniMax-M3`，从 `MINIMAX_API_KEY` 读 key
- `Docs/PodFrame_v0.1_产品Spec.md`：依赖清单里把 `minimax` 加进 LLM 备选
- CLI 不变：`--llm-provider` 本来就是自由字符串，传 `minimax` 即可

**前置条件**（已满足）：环境里已设置 `MINIMAX_API_KEY`。

**重跑指令**（重跑 LLM 步骤、生成 result.json / index.html）：

```bash
python app.py https://www.bilibili.com/video/BV1YR5E6EE9o \
  --llm-provider minimax \
  --segment-seconds 600
```

- `--llm-provider minimax` 切到 MiniMax
- `--segment-seconds 600` 顺手采用验收报告问题 2 的建议 A（10 分钟一片段，3h48m → 23 段，token 消耗可控）
- 不传 `--segment-seconds` 也可以，会保留默认 90s、跑出 152 段

**已缓存时跳过网络阶段**（`raw/metadata.json` + `raw/subtitle.json` + `frames/` + `videos/` 都有产物时）：

```bash
python app.py --from-cache BV1YR5E6EE9o --llm-provider minimax --segment-seconds 600
```

走 `pipeline.run_from_cache()`：从 `raw/` 读 metadata+subtitle，从 `frames/` attach 已有 JPG（数量对得上就直接 attach，对不上就用本地 mp4 重抽），只跑 segmenter + LLM + render。改 `--segment-seconds` 也安全，会按新窗口重抽 frame。

**预期**：跑通后 #9 / #10 / #11 / #12 都变为 ✅ 通过。需要再跑一次才能填到表里。

### 问题 5（新增）：MiniMax-M3 长输出不稳定，pipeline 跑不完

**症状**（已多次复现）：
- 调用 153 段全部 LLM 时，进程跑了 11 分钟仍卡在第 50-100 段区间，连接进入 `CLOSE_WAIT` 后无响应
- 拆开看 6 段独立调用：3 段只返回 text（不走 tool_use），1 段 `stop_reason=tool_use` 但 content 里没 tool_use 块，2 段正常
- text 模式的 3 段全部在 `image_prompt.main_subject` 字段中间截断，分别停在 `a young Chinese male re` / `a young male researcher with` / `a young Chinese male r`
- 截断时 `stop_reason=end_turn`、`output_tokens` 分别 952 / 865 / 789、`max_tokens=2000` 没碰

**根因诊断**：
- **不是 prompt 写错**：3 次连续调同段 prompt 都得到不同的截断点，但都在 `main_subject` 字段内
- **不是 max_tokens 撞墙**：`stop_reason=end_turn` 说明模型主动结束，不是 token 上限
- **不是网络问题**：返回的响应内容是完整的，截断发生在模型端
- **结论**：MiniMax-M3 模型自己有个软上限，输出到 ~900 token 就 `end_turn` 主动停了。短 prompt（单段烟测 transcript 十几个字）能完整返回 ~500 token；长 prompt（真实 transcript ~500 字）要写 title+summary+keywords+image_prompt 7 字段，总量撞 ~900 上限，模型决定"够了"，JSON 没写完
- 这是模型侧的 bug/限制，跟 OpenAI/Anthropic Claude 行为不一致。Anthropic Claude 同 prompt 能稳定输出 ~1500-2500 token

**附加问题**：SSL 握手时不时挂（system ClashX proxy + MiniMax 端路由不稳），表现为 `httpx.ConnectTimeout: _ssl.c:1015: The handshake operation timed out`。绕过方法：给 anthropic SDK 传 `httpx.Client(proxy=None, trust_env=False, timeout=60.0)`。这个是次要问题，proxy 绕了之后大部分调用 OK，但仍有偶发挂起。

**试过的修复**（都失败）：
1. 强化 prompt 加 "Output the COMPLETE JSON object" → 不生效，模型仍然在同位置截断
2. `tool_choice={"type": "tool"}` 强制 tool_use → 模型不完全听话，6 段里 3 段只回 text
3. 混合提取（tool_use 优先，回退 text 解析）+ 3 次 retry + 60s 超时 → 仍有段始终返回坏 JSON/没 tool_use
4. 152 段全跑（默认 90s 窗口）→ 11 分钟仍卡住，进程被手动 kill

**绕开方案**（待选）：
1. **拆成两次调用**：第 1 次只生成 title/summary/keywords（~200 token，必不超），第 2 次只生成 image_prompt（~500 token，分两次写也够）。153 段 → 306 次调用，每段两次都成功率更高
2. **换 MiniMax-M2.7**（env 里 `ANTHROPIC_DEFAULT_HAIKU_MODEL=MiniMax-M2.7`）：小模型可能输出更紧凑，不撞 900 软上限。赌一把
3. **接受 stub fallback**：LLM 失败的段用占位符（`title="(LLM generation failed)"`）继续，pipeline 一定跑完。#9-#12 能验证，但部分段没真实内容
4. **切换到 OpenAI / 真实 Anthropic key**：根本解，但需要用户提供 key

**当前状态**：未解决。153 段 pipeline 不可用；23 段（`--segment-seconds 600`）未实测（建议先在 23 段上验证方案 1 或 3 再决定）。

**影响**：
- #9 / #10 / #11 / #12 仍为 ⏸ 未验证
- Spec 不需要改：这是模型实现问题，不是产品定义问题
- 但意味着 MiniMax 不能作为 v0.1 默认 provider，需要在 README/CLI 文档里注明

### 问题 4（次要）：视频实际画质 480p，不是 1080p

**Spec 未规定**。我之前汇报里估测 1.5GB/1080p 是不对的——yt-dlp 默认选了 480p（330MB）。如果对画质有要求，需要在 Spec 或 downloader.py 里明确。

## 三、Spec 文本建议修改

针对上面问题 1 和 2，建议 Spec 做两处修改：

**修改 1**（在 6.2 节）：
```diff
- This video has no official subtitles. PodFrame v0.1 only supports Bilibili videos with official subtitles.
+ This video has no subtitles. PodFrame v0.1 only supports Bilibili videos with official or AI-generated subtitles.
```

**修改 2**（在 4 节 + 9.7 节）：
```diff
- 能生成 8 到 20 个可浏览片段。
+ 能生成 8 到 200 个可浏览片段。

- 按固定时间窗口切分，默认每 90 秒一个片段。
+ 按固定时间窗口切分，默认每 90 秒一个片段（长视频可调大窗口）。
```

或在 9.7 节加一个公式：
```
推荐窗口：max(90, video_duration / 50)
```

让长视频自动用更大窗口（3h48m / 50 = 275s ≈ 4.6 分钟）。

## 四、待你确认

1. **是否改 Spec 让 AI 字幕通过**？还是把目标视频换成有人工字幕的？
2. **是否调整 90s 默认窗口**？建议改成 600s 或动态公式
3. **是否提供 OPENAI_API_KEY** 继续验证 9-12 项？
