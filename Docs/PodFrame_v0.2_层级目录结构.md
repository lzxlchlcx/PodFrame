# PodFrame v0.2 特性：层级目录结构

## 背景

v0.1 的分段是**平铺结构**：所有 segment 按 id 顺序排列，没有分组。对于 1 小时以内的视频，20 个平铺卡片足够浏览。但对于 3+ 小时的长视频（如访谈、讲座、播客），平铺结构暴露了两个问题：

1. **导航困难**：30-40 张卡片平铺，用户找不到自己感兴趣的部分
2. **分段过粗**：v0.1 曾用 `"Target: up to 20 segments"` 的硬上限，导致 LLM 为了凑数量把 3 小时内容塞进最后一段（参见 v0.1 的 seg_020 问题）

v0.1 已通过 prompt 改为时长目标（`5-10 minutes per segment, no upper count limit`）+ validator 兜底（`max_segment_duration=900s` 强制拆分）缓解了问题 2。但问题 1 仍然存在——用户需要一个**目录**来快速定位。

## 目标

把手册从：

> 30-40 个平铺 segment（一个长列表）

变成：

> 5-15 个一级章节，每个章节下有若干二级小节（3-10 分钟）

用户先扫一级目录定位大方向，再展开二级小节看细节。

## 示例

```
Part 1: Anthropic 工作经历
  1.1 公司文化与协作方式          [0:00 - 12:30]
  1.2 模型训练流程               [12:30 - 25:00]
  1.3 安全研究与对齐             [25:00 - 38:00]

Part 2: AI 行业趋势
  2.1 模型规模化与瓶颈           [38:00 - 52:00]
  2.2 产品化路径                 [52:00 - 63:00]
  2.3 开源与闭源之争             [63:00 - 78:00]

Part 3: 未来预测与建议
  3.1 AGI 时间线                 [78:00 - 90:00]
  3.2 给研究者的建议             [90:00 - 105:00]
```

## 需要改动的部分

### 1. Schema (`podframe/schema.py`)

Segment 新增字段：

```python
class Segment(BaseModel):
    # ... 现有字段 ...
    level: Literal["chapter", "section"] = "section"  # 一级章节 or 二级小节
    parent_id: str | None = None                       # 属于哪个一级章节（二级小节才有）
    order: int = 0                                     # 在同级中的顺序
```

或者更轻量的方案——不改 Segment，新增 `Part` 模型：

```python
class Part(BaseModel):
    id: str                    # "part_001"
    title: str                 # 一级章节标题
    start: float
    end: float
    segment_ids: list[str]     # 包含哪些二级 segment
```

`Result` 新增：

```python
class Result(BaseModel):
    video: Video
    parts: list[Part]          # 一级目录
    segments: list[Segment]    # 二级小节（平铺，通过 segment_ids 关联）
    global_summary: str = ""
    global_keywords: list[str] = Field(default_factory=list)
```

### 2. Semantic Segmentation Prompt (`podframe/prompt_generator.py`)

两阶段输出或一次性嵌套输出：

**方案 A：一次 LLM 调用，输出嵌套结构**

```json
{
  "parts": [
    {
      "title": "Anthropic 工作经历",
      "start": 0.0,
      "end": 2280.0,
      "sections": [
        {"start": 0.0, "end": 750.0, "chapter": "公司文化与协作方式"},
        {"start": 750.0, "end": 1500.0, "chapter": "模型训练流程"},
        {"start": 1500.0, "end": 2280.0, "chapter": "安全研究与对齐"}
      ]
    }
  ]
}
```

优点：一次调用，结构完整。缺点：长视频 prompt 输出可能很长，LLM 不一定严格嵌套。

**方案 B：两次 LLM 调用**

1. 第一次：粗分 → 生成 5-15 个一级章节（`{start, end, title}`）
2. 第二次：对每个一级章节，细分为 3-10 分钟的二级小节

优点：每步简单，LLM 不容易出错。缺点：多一次 API 调用。

### 3. Validator (`validate_semantic_segments`)

新增约束：

```python
# 一级章节
max_parts: int = 20            # 一级章节数量上限
part_duration_range: (300, 3600)  # 一级章节建议 5-60 分钟

# 二级小节（叶子节点）
max_section_duration: float = 900  # 15 分钟硬上限（沿用 v0.1）
target_section_duration: float = 420  # 7 分钟目标
```

### 4. HTML 模板 (`templates/board.html.j2`)

从平铺卡片改为分组布局：

```
┌─────────────────────────────────────────┐
│ 视频标题                                 │
│ 全局摘要                                 │
│ 全局关键词标签                            │
├─────────────────────────────────────────┤
│ ▶ Part 1: Anthropic 工作经历  [0:00-38:00]│
│   ┌──────┐ ┌──────┐ ┌──────┐           │
│   │ 1.1  │ │ 1.2  │ │ 1.3  │           │
│   │卡片  │ │卡片  │ │卡片  │           │
│   └──────┘ └──────┘ └──────┘           │
│ ▶ Part 2: AI 行业趋势    [38:00-78:00]  │
│   ┌──────┐ ┌──────┐ ┌──────┐           │
│   │ 2.1  │ │ 2.2  │ │ 2.3  │           │
│   │卡片  │ │卡片  │ │卡片  │           │
│   └──────┘ └──────┘ └──────┘           │
└─────────────────────────────────────────┘
```

交互：
- 一级章节可折叠/展开（默认展开）
- 顶部有快速导航目录（点击跳转到对应 Part）

### 5. Pipeline (`podframe/pipeline.py`)

`run()` 和 `run_from_cache()` 中，segment plan 阶段生成嵌套结构，后续阶段（frame extraction、per-segment LLM）只处理叶子节点（二级小节）。渲染时把 Part 和 Segment 组合传给模板。

## 约束

- 一级章节：5-15 个，最多 20 个；时长 5-60 分钟
- 二级小节：3-10 分钟，最长不超过 15 分钟
- 短视频（< 30 分钟）可以不生成一级章节，直接平铺
- 所有二级小节都有 frame、insights、summary 等完整字段
- 一级章节是纯导航容器，不包含 frame/insights

## 兼容性

- `result.json` 格式变化：新增 `parts` 字段，`segments` 仍为平铺列表
- 旧版 `result.json`（无 `parts`）仍可加载，`parts` 默认为空列表，模板回退到平铺渲染
- `segments_content.json` 不变（仍是全局 summary + per-segment 内容）
- `segments_plan.json` 新增嵌套结构
