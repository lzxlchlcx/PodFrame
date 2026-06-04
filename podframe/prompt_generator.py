from __future__ import annotations

import json
import os

from podframe import segmenter
from podframe.schema import ImagePrompt, Segment, SegmentInsight, TranscriptItem, Video


class LLMGenerationError(RuntimeError):
    pass


def generate_segment_content(
    video: Video,
    segments: list[Segment],
    provider: str = "openai",
    *,
    progress: "rich.progress.Progress | None" = None,
    task_id: "int | None" = None,
) -> list[Segment]:
    """Fill each segment with title, summary, and (optionally) an insight."""
    results: list[Segment] = []
    for i, segment in enumerate(segments):
        results.append(generate_one_segment_content(video, segment, provider=provider))
        if progress is not None and task_id is not None:
            progress.update(task_id, completed=i + 1)
    return results


def generate_one_segment_content(video: Video, segment: Segment, provider: str = "openai") -> Segment:
    """Generate display copy and (optionally) a SegmentInsight for a single segment."""
    prompt = build_prompt(video, segment)

    if provider == "openai":
        payload = _call_openai(prompt)
    elif provider == "anthropic":
        payload = _call_anthropic(prompt)
    elif provider == "minimax":
        payload = _call_minimax(prompt)
    elif provider == "deepseek":
        payload = _call_deepseek(prompt)
    else:
        raise LLMGenerationError(f"Unsupported LLM provider: {provider}")

    if not isinstance(payload, dict):
        raise LLMGenerationError("LLM response is not a parseable JSON object")

    insights = parse_segment_insights(payload.get("insights"))
    return segment.model_copy(
        update={
            "title": str(payload.get("title", segment.title)),
            "summary": str(payload.get("summary", segment.summary)),
            "insights": insights,
        }
    )


def parse_segment_insights(payload: object) -> SegmentInsight | None:
    """Parse a provider's `insights` value into a SegmentInsight, or None.

    `insights` is nullable: segments without a real knowledge payload
    (intros, sign-offs, pure transitions) emit `null`. When the object is
    present, `concept` and `explanation` must be non-empty strings and
    `image_prompt` must be a complete ImagePrompt payload.
    """
    if payload is None:
        return None
    if not isinstance(payload, dict):
        raise LLMGenerationError("insights must be an object or null")
    concept = str(payload.get("concept", "")).strip()
    if not concept:
        raise LLMGenerationError("insights.concept is empty but insights object was provided")
    explanation = str(payload.get("explanation", "")).strip()
    if not explanation:
        raise LLMGenerationError("insights.explanation is empty but insights object was provided")
    return SegmentInsight(
        concept=concept,
        explanation=explanation,
        image_prompt=parse_image_prompt(payload.get("image_prompt")),
    )


def parse_image_prompt(payload: object) -> ImagePrompt:
    """Parse a provider response into the normalized ImagePrompt structure."""
    if not isinstance(payload, dict):
        raise LLMGenerationError("LLM image prompt payload is not a JSON object")

    required_fields = ["visual_type", "main_subject", "scene", "style", "mood", "avoid", "prompt"]
    missing_fields = [field for field in required_fields if field not in payload]
    if missing_fields:
        raise LLMGenerationError(f"LLM image prompt payload is missing fields: {missing_fields}")

    return ImagePrompt(
        visual_type=str(payload["visual_type"]),
        main_subject=str(payload["main_subject"]),
        scene=str(payload["scene"]),
        style=str(payload["style"]),
        mood=str(payload["mood"]),
        avoid=str(payload["avoid"]),
        prompt=str(payload["prompt"]),
    )


def build_prompt(video: Video, segment: Segment) -> str:
    """Return the prompt used to request structured JSON for one segment."""
    chapter_line = (
        f"Segment chapter (central idea, from semantic segmentation): {segment.chapter}\n"
        if segment.chapter
        else "Segment chapter: (not provided)\n"
    )
    return (
        "You are generating content for a local knowledge board built from one Bilibili interview video.\n"
        "Return JSON only.\n"
        "Required JSON shape:\n"
        "{\n"
        "  \"title\": string,\n"
        "  \"summary\": string,\n"
        "  \"insights\": {\n"
        "    \"concept\": string,\n"
        "    \"explanation\": string,\n"
        "    \"image_prompt\": {\n"
        "      \"visual_type\": string,\n"
        "      \"main_subject\": string,\n"
        "      \"scene\": string,\n"
        "      \"style\": string,\n"
        "      \"mood\": string,\n"
        "      \"avoid\": string,\n"
        "      \"prompt\": string\n"
        "    }\n"
        "  } | null\n"
        "}\n\n"
        f"Video title: {video.title}\n"
        f"Segment id: {segment.id}\n"
        f"Segment start seconds: {segment.start}\n"
        f"Segment end seconds: {segment.end}\n"
        f"{chapter_line}"
        f"Segment transcript:\n{segment.transcript}\n"
        "Use Chinese for title, summary, concept, and explanation. Keep image_prompt in English.\n"
        "Do not include any text outside the JSON object.\n"
        "IMPORTANT: Output the COMPLETE JSON object. Do not stop until the closing `}` of image_prompt.\n\n"
        "Field rules:\n"
        "- `summary` is 1-2 Chinese sentences (≤120 chars total) with NARRATIVE DENSITY. "
        "A reader should be able to understand the segment without re-reading the transcript. "
        "Sentence 1: the headline claim + its cause (A干了B，因为C / A认为X，因为Y). "
        "Sentence 2 (when the claim needs grounding): the concrete example, data point, "
        "named entity, contrast, or analogy the speaker used — the detail that makes the "
        "claim tangible. Density target: like a news lead with the who/what/why and the "
        "specific fact that matters. Anti-pattern: a single sentence that only restates the "
        "headline — that is a title, not a summary.\n"
        "- `insights` is NULL when the segment has no real knowledge payload: intros, "
        "sign-offs, pure transitions, or small talk that conveys no concept.\n"
        "- `insights` is an object ONLY when the segment contains a concrete concept "
        "worth highlighting — an academic term, a historical event, a vivid 比喻 "
        "(metaphor) that crystallizes an idea, or a non-obvious fact.\n"
        "- `concept` = a short Chinese phrase (5-15 chars) naming the central idea.\n"
        "- `explanation` = a 1-3 sentence Chinese gloss that grounds the concept for a reader "
        "who has not heard this term/event before. Define it, give the key fact, or sketch "
        "the metaphor.\n"
        "- If a 比喻 is what makes the concept click, the metaphor may also appear in "
        "`image_prompt.prompt` so the visualization carries it.\n"
    )


def _parse_json(text: str) -> object:
    stripped = _strip_code_fence(text)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise LLMGenerationError(f"Failed to parse LLM JSON: {exc}") from exc


def _strip_code_fence(text: str) -> str:
    """Strip a leading ```json / ``` and trailing ``` from LLM output, if present."""
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _call_openai(prompt: str) -> object:
    from openai import OpenAI

    client = OpenAI()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
        response_format={"type": "json_object"},
    )
    text = response.choices[0].message.content
    return _parse_json(text)


def _call_anthropic(prompt: str) -> object:
    import anthropic

    client = anthropic.Anthropic()
    model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
    return _call_with_retry(lambda: _messages_create_tooled(client, model, prompt))


def _call_minimax(prompt: str) -> object:
    import anthropic
    import httpx

    client = anthropic.Anthropic(
        api_key=os.getenv("MINIMAX_API_KEY"),
        base_url=os.getenv("MINIMAX_BASE_URL", "https://api.minimaxi.com/anthropic"),
        http_client=httpx.Client(proxy=None, trust_env=False, timeout=60.0),
    )
    model = os.getenv("MINIMAX_MODEL", "MiniMax-M3")
    return _call_with_retry(lambda: _messages_create_tooled(client, model, prompt))


_DEEPSEEK_THINKING_EXTRA_BODY = {
    "thinking": {"type": "enabled"},
    "reasoning_effort": "medium",
}


def _call_deepseek(prompt: str, *, thinking: bool = False) -> object:
    """Call DeepSeek chat-completions, optionally with thinking mode enabled.

    When `thinking=True`, adds `extra_body={"thinking": ..., "reasoning_effort": ...}`
    to the request and omits `temperature` (DeepSeek rejects sampling params in
    thinking mode). When `thinking=False`, uses `temperature=0.2` for light
    determinism.
    """
    from openai import OpenAI

    client = OpenAI(
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    )
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
    kwargs: dict = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"},
    }
    if thinking:
        kwargs["extra_body"] = _DEEPSEEK_THINKING_EXTRA_BODY
    else:
        kwargs["temperature"] = 0.2
    response = client.chat.completions.create(**kwargs)
    text = response.choices[0].message.content
    return _parse_json(text)


_SEGMENT_TOOL = {
    "name": "emit_segment",
    "description": "Emit a complete Segment content payload as a single tool call.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "summary": {"type": "string"},
            "insights": {
                "anyOf": [
                    {
                        "type": "object",
                        "properties": {
                            "concept": {"type": "string"},
                            "explanation": {"type": "string"},
                            "image_prompt": {
                                "type": "object",
                                "properties": {
                                    "visual_type": {"type": "string"},
                                    "main_subject": {"type": "string"},
                                    "scene": {"type": "string"},
                                    "style": {"type": "string"},
                                    "mood": {"type": "string"},
                                    "avoid": {"type": "string"},
                                    "prompt": {"type": "string"},
                                },
                                "required": ["visual_type", "main_subject", "scene", "style", "mood", "avoid", "prompt"],
                            },
                        },
                        "required": ["concept", "explanation", "image_prompt"],
                    },
                    {"type": "null"},
                ]
            },
        },
        "required": ["title", "summary", "insights"],
    },
}


_SEMANTIC_SEGMENTS_TOOL = {
    "name": "emit_semantic_segments",
    "description": "Emit the LLM-generated semantic segmentation of a video transcript.",
    "input_schema": {
        "type": "object",
        "properties": {
            "segments": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "properties": {
                        "start": {"type": "number", "description": "start time in seconds, inclusive"},
                        "end": {"type": "number", "description": "end time in seconds, exclusive"},
                        "chapter": {"type": "string", "description": "central idea of this segment, 5-15 Chinese characters"},
                    },
                    "required": ["start", "end", "chapter"],
                },
            }
        },
        "required": ["segments"],
    },
}


def _messages_create_tooled(client, model: str, prompt: str):
    return client.messages.create(
        model=model,
        max_tokens=2000,
        tools=[_SEGMENT_TOOL],
        tool_choice={"type": "tool", "name": _SEGMENT_TOOL["name"]},
        messages=[{"role": "user", "content": prompt}],
    )


def _messages_create_tooled_semantic(client, model: str, prompt: str):
    return client.messages.create(
        model=model,
        max_tokens=4000,
        tools=[_SEMANTIC_SEGMENTS_TOOL],
        tool_choice={"type": "tool", "name": _SEMANTIC_SEGMENTS_TOOL["name"]},
        messages=[{"role": "user", "content": prompt}],
    )


def _call_with_retry(call_fn, attempts: int = 3) -> object:
    """Call the LLM and retry once if the response fails to parse as JSON."""
    last_error: Exception | None = None
    for attempt in range(attempts):
        response = call_fn()
        try:
            return _extract_payload(response)
        except LLMGenerationError as exc:
            last_error = exc
    raise LLMGenerationError(
        f"LLM response did not parse as JSON after {attempts} attempts: {last_error}"
    )


def _extract_payload(response) -> dict:
    """Extract a JSON payload from the response: prefer tool_use, fall back to text."""
    for block in response.content:
        if getattr(block, "type", None) == "tool_use":
            return block.input
    text = next(
        (block.text for block in response.content if getattr(block, "type", None) == "text"),
        "",
    )
    if not text:
        raise LLMGenerationError("LLM response had no tool_use or text block")
    return _parse_json(text)


def _extract_text(response) -> str:
    """Return the first text content block, skipping thinking blocks."""
    for block in response.content:
        if getattr(block, "type", None) == "text":
            return block.text
    raise LLMGenerationError("LLM response contained no text content block")


# ---------------------------------------------------------------------------
# Semantic segmentation: LLM-driven, with fixed-window fallback at caller level
# ---------------------------------------------------------------------------


def build_semantic_segmentation_prompt(video: Video, transcript: list[TranscriptItem]) -> str:
    """Build the prompt asking the LLM to segment the entire transcript."""
    numbered = "\n".join(
        f"[#{i:04d} {item.start:.2f}-{item.end:.2f}] {item.text}"
        for i, item in enumerate(transcript)
    )
    return (
        "You are segmenting a long Bilibili interview transcript into semantic chapters for a "
        "visual knowledge board.\n"
        f"Video title: {video.title}\n"
        f"Video duration: {video.duration:.1f} seconds\n"
        f"Transcript items: {len(transcript)}\n"
        "Target: 5-10 minutes per segment. No upper count limit — create as many "
        "segments as the content requires. Every distinct topic, subtopic, or major "
        "shift in the discussion should become its own segment. Do not collapse "
        "multiple topics into one segment to reduce the count. "
        "Never produce fewer than 3 segments when the transcript has more than 60 items.\n\n"
        "Numbered transcript (one item per line, [index start-end] prefix):\n"
        f"{numbered}\n\n"
        "Output format — return ONLY this JSON object, no prose, no markdown fence:\n"
        "{\n"
        '  "segments": [\n'
        '    {"start": 0.0,  "end": 91.17, "chapter": "怕鸡汤，自知教书"},\n'
        '    {"start": 91.17, "end": 266.44, "chapter": "我是谁与三个问题"}\n'
        "  ]\n"
        "}\n\n"
        "Rules:\n"
        "- Field names are EXACTLY: start, end, chapter (lowercase). Do NOT use "
        "start_time / end_time / title / time_start / begin.\n"
        "- segments must be sorted by start and non-overlapping (end[i] <= start[i+1])\n"
        "- 0 <= start < end <= video.duration\n"
        "- Prefer boundaries at natural topic shifts; allow up to ~3s slack around item boundaries\n"
        "- 'chapter' = a short Chinese phrase (5-15 chars) naming the central idea\n"
    )


def _call_openai_semantic(prompt: str) -> object:
    from openai import OpenAI

    client = OpenAI()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
        response_format={"type": "json_object"},
    )
    return _parse_json(response.choices[0].message.content)


def _call_anthropic_semantic(prompt: str) -> object:
    import anthropic

    client = anthropic.Anthropic()
    model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
    return _call_with_retry(
        lambda: _messages_create_tooled_semantic(client, model, prompt), attempts=3
    )


def _call_minimax_semantic(prompt: str) -> object:
    import anthropic
    import httpx

    client = anthropic.Anthropic(
        api_key=os.getenv("MINIMAX_API_KEY"),
        base_url=os.getenv("MINIMAX_BASE_URL", "https://api.minimaxi.com/anthropic"),
        http_client=httpx.Client(proxy=None, trust_env=False, timeout=60.0),
    )
    model = os.getenv("MINIMAX_MODEL", "MiniMax-M3")
    return _call_with_retry(
        lambda: _messages_create_tooled_semantic(client, model, prompt), attempts=3
    )


def _call_deepseek_semantic(prompt: str) -> object:
    """Semantic segmentation call — uses thinking mode for the long-transcript task."""
    return _call_deepseek(prompt, thinking=True)


def validate_semantic_segments(
    raw: list[dict],
    video_duration: float,
    *,
    min_segments: int = 3,
    max_segment_duration: float = 900.0,
    eps: float = 0.5,
) -> list[dict]:
    """Validate a list of LLM-returned {start,end,chapter} dicts.

    Returns the list sorted by start with timestamps clamped to [0, duration].
    Raises LLMGenerationError on any structural problem. Segments exceeding
    max_segment_duration (default 900s = 15min) are force-split at their
    midpoint to prevent unreasonably coarse chapters.
    """
    if len(raw) < min_segments:
        raise LLMGenerationError(
            f"Too few segments from LLM: {len(raw)} < {min_segments}"
        )

    normalized: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            raise LLMGenerationError("Semantic segment item is not an object")
        try:
            start = float(item["start"])
            end = float(item["end"])
            chapter = str(item["chapter"]).strip()
        except (KeyError, TypeError, ValueError) as exc:
            raise LLMGenerationError(
                f"Semantic segment missing/invalid start/end/chapter: {exc}"
            ) from exc
        if end - start <= 0:
            raise LLMGenerationError(
                f"Empty or inverted semantic segment: start={start}, end={end}"
            )
        if start < -eps or end > video_duration + eps:
            raise LLMGenerationError(
                f"Semantic segment out of range: start={start}, end={end}, "
                f"duration={video_duration}"
            )
        normalized.append(
            {
                "start": max(0.0, start),
                "end": min(video_duration, end),
                "chapter": chapter,
            }
        )

    normalized.sort(key=lambda x: x["start"])
    for i in range(len(normalized) - 1):
        if normalized[i]["end"] - normalized[i + 1]["start"] > eps:
            raise LLMGenerationError(
                f"Semantic segments overlap or out of order: "
                f"{normalized[i]['start']}-{normalized[i]['end']} vs "
                f"{normalized[i + 1]['start']}-{normalized[i + 1]['end']}"
            )

    # Force-split any segment exceeding max_segment_duration
    split: list[dict] = []
    for seg in normalized:
        duration = seg["end"] - seg["start"]
        if duration <= max_segment_duration:
            split.append(seg)
            continue
        n_parts = int(duration // max_segment_duration) + 1
        part_len = duration / n_parts
        for j in range(n_parts):
            split.append(
                {
                    "start": seg["start"] + j * part_len,
                    "end": min(seg["start"] + (j + 1) * part_len, seg["end"]),
                    "chapter": seg["chapter"],
                }
            )
    return split


def _transcript_for_window(
    transcript: list[TranscriptItem], start: float, end: float
) -> list[TranscriptItem]:
    """Return transcript items that overlap the [start, end) window."""
    return [item for item in transcript if item.end > start and item.start < end]


def _materialize_segment(
    video: Video,
    item: dict,
    index: int,
    transcript: list[TranscriptItem],
) -> Segment:
    """Build a Segment from a validated {start,end,chapter} dict."""
    start, end = item["start"], item["end"]
    window_texts = [t.text for t in _transcript_for_window(transcript, start, end)]
    return Segment(
        id=f"seg_{index:03d}",
        start=round(start, 3),
        end=round(end, 3),
        transcript="".join(window_texts),
        bilibili_jump_url=segmenter.build_bilibili_jump_url(video, start),
        chapter=item["chapter"],
    )


def generate_semantic_segments(
    video: Video,
    transcript: list[TranscriptItem],
    provider: str = "openai",
    *,
    min_segments: int = 3,
) -> list[Segment]:
    """Call the LLM to produce semantically meaningful segments.

    Raises LLMGenerationError on parse failure, empty list, or invalid timestamps.
    The caller (pipeline.split_with_fallback) catches this and falls back to
    segmenter.split_transcript.
    """
    prompt = build_semantic_segmentation_prompt(video, transcript)
    if provider == "openai":
        payload = _call_openai_semantic(prompt)
    elif provider == "anthropic":
        payload = _call_anthropic_semantic(prompt)
    elif provider == "minimax":
        payload = _call_minimax_semantic(prompt)
    elif provider == "deepseek":
        payload = _call_deepseek_semantic(prompt)
    else:
        raise LLMGenerationError(f"Unsupported LLM provider: {provider}")

    if not isinstance(payload, dict):
        raise LLMGenerationError("Semantic segmentation payload is not a JSON object")

    raw = payload.get("segments")
    if not isinstance(raw, list) or not raw:
        raise LLMGenerationError("Semantic segmentation returned no segments")

    items = validate_semantic_segments(
        raw, video.duration, min_segments=min_segments
    )
    return [
        _materialize_segment(video, item, i + 1, transcript)
        for i, item in enumerate(items)
    ]


# ---------------------------------------------------------------------------
# Global summary: one LLM call after per-segment runs
# ---------------------------------------------------------------------------


_GLOBAL_SUMMARY_TOOL = {
    "name": "emit_global_summary",
    "description": "Emit the whole-video summary and global keyword list as a single tool call.",
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {
                "type": "string",
                "description": "One-sentence Chinese summary of the whole video (≤60 chars).",
            },
            "keywords": {
                "type": "array",
                "items": {"type": "string"},
                "description": "3-8 Chinese keywords naming the dominant topics of the video.",
            },
        },
        "required": ["summary", "keywords"],
    },
}


def build_global_summary_prompt(video: Video, segments: list[Segment]) -> str:
    """Build the prompt asking the LLM to summarize the whole video in one line + global keywords.

    Inputs the per-segment `chapter` and `summary` as references — the LLM only
    needs the high-level structure, not the full transcript.
    """
    lines = [
        f"Video title: {video.title}",
        f"Video duration: {video.duration:.1f}s",
        f"{len(segments)} segments (chapter + summary):",
    ]
    for i, seg in enumerate(segments, 1):
        chapter = seg.chapter or "(no chapter)"
        summary = seg.summary or "(no summary)"
        lines.append(f'{i}. [{seg.start:.2f}-{seg.end:.2f}s] chapter="{chapter}" summary="{summary}"')
    body = "\n".join(lines)
    return (
        "You are summarizing a long Bilibili interview video for a local knowledge board.\n"
        "You are given the per-segment chapter and a short summary of each segment.\n"
        "Produce a single-sentence whole-video summary and a small list of global keywords.\n\n"
        f"{body}\n\n"
        "Output format — return ONLY this JSON object, no prose, no markdown fence:\n"
        "{\n"
        '  "summary": "一句话总结整段视频（中文，不超过 60 个字）",\n'
        '  "keywords": ["关键词1", "关键词2", "..."]\n'
        "}\n\n"
        "Rules:\n"
        "- `summary` is in Chinese, one sentence, ≤ 60 characters\n"
        "- `keywords` is 3-8 short Chinese phrases naming the dominant topics, "
        "named entities, and recurring concepts across segments\n"
        "- Field names are EXACTLY: summary, keywords (lowercase)\n"
    )


def _call_openai_global(prompt: str) -> object:
    from openai import OpenAI

    client = OpenAI()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
        response_format={"type": "json_object"},
    )
    return _parse_json(response.choices[0].message.content)


def _call_anthropic_global(prompt: str) -> object:
    import anthropic

    client = anthropic.Anthropic()
    model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
    return _call_with_retry(
        lambda: _messages_create_tooled_global(client, model, prompt), attempts=3
    )


def _call_minimax_global(prompt: str) -> object:
    import anthropic
    import httpx

    client = anthropic.Anthropic(
        api_key=os.getenv("MINIMAX_API_KEY"),
        base_url=os.getenv("MINIMAX_BASE_URL", "https://api.minimaxi.com/anthropic"),
        http_client=httpx.Client(proxy=None, trust_env=False, timeout=60.0),
    )
    model = os.getenv("MINIMAX_MODEL", "MiniMax-M3")
    return _call_with_retry(
        lambda: _messages_create_tooled_global(client, model, prompt), attempts=3
    )


def _call_deepseek_global(prompt: str) -> object:
    """Global summary call — short, structured task; no thinking mode by default."""
    return _call_deepseek(prompt, thinking=False)


def _messages_create_tooled_global(client, model: str, prompt: str):
    return client.messages.create(
        model=model,
        max_tokens=600,
        tools=[_GLOBAL_SUMMARY_TOOL],
        tool_choice={"type": "tool", "name": _GLOBAL_SUMMARY_TOOL["name"]},
        messages=[{"role": "user", "content": prompt}],
    )


def generate_global_summary(
    video: Video, segments: list[Segment], provider: str = "openai"
) -> tuple[str, list[str]]:
    """One-shot global LLM call: produce whole-video summary + global keyword list.

    Returns (summary, keywords). Raises LLMGenerationError on parse failure or
    missing/empty fields. Uses default settings (no DeepSeek thinking) since
    this is a short, structured task.
    """
    prompt = build_global_summary_prompt(video, segments)
    if provider == "openai":
        payload = _call_openai_global(prompt)
    elif provider == "anthropic":
        payload = _call_anthropic_global(prompt)
    elif provider == "minimax":
        payload = _call_minimax_global(prompt)
    elif provider == "deepseek":
        payload = _call_deepseek_global(prompt)
    else:
        raise LLMGenerationError(f"Unsupported LLM provider: {provider}")

    if not isinstance(payload, dict):
        raise LLMGenerationError("Global summary payload is not a JSON object")

    summary = str(payload.get("summary", "")).strip()
    if not summary:
        raise LLMGenerationError("Global summary is empty")
    raw_keywords = payload.get("keywords", [])
    if not isinstance(raw_keywords, list) or not raw_keywords:
        raise LLMGenerationError("Global keywords is empty or not a list")
    keywords = [str(k).strip() for k in raw_keywords if str(k).strip()]
    if not keywords:
        raise LLMGenerationError("Global keywords contains only empty strings")
    return summary, keywords
