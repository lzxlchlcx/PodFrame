from __future__ import annotations

import json
import os

from podframe import segmenter
from podframe.schema import ImagePrompt, Segment, TranscriptItem, Video


class LLMGenerationError(RuntimeError):
    pass


def generate_segment_content(
    video: Video,
    segments: list[Segment],
    provider: str = "openai",
) -> list[Segment]:
    """Fill each segment with title, summary, keywords, and image prompt content."""
    return [generate_one_segment_content(video, segment, provider=provider) for segment in segments]


def generate_one_segment_content(video: Video, segment: Segment, provider: str = "openai") -> Segment:
    """Generate display copy and an ImagePrompt for a single segment."""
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

    image_prompt = parse_image_prompt(payload.get("image_prompt"))
    return segment.model_copy(
        update={
            "title": str(payload.get("title", segment.title)),
            "summary": str(payload.get("summary", segment.summary)),
            "keywords": [str(keyword) for keyword in payload.get("keywords", segment.keywords)],
            "image_prompt": image_prompt,
        }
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
        "  \"keywords\": [string, ...],\n"
        "  \"image_prompt\": {\n"
        "    \"visual_type\": string,\n"
        "    \"main_subject\": string,\n"
        "    \"scene\": string,\n"
        "    \"style\": string,\n"
        "    \"mood\": string,\n"
        "    \"avoid\": string,\n"
        "    \"prompt\": string\n"
        "  }\n"
        "}\n\n"
        f"Video title: {video.title}\n"
        f"Segment id: {segment.id}\n"
        f"Segment start seconds: {segment.start}\n"
        f"Segment end seconds: {segment.end}\n"
        f"{chapter_line}"
        f"Segment transcript:\n{segment.transcript}\n"
        "Use Chinese for title, summary, and keywords. Keep image_prompt in English.\n"
        "Do not include any text outside the JSON object.\n"
        "IMPORTANT: Output the COMPLETE JSON object. Do not stop until the closing `}` of image_prompt.\n"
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


def _call_deepseek(prompt: str) -> object:
    from openai import OpenAI

    client = OpenAI(
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    )
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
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
            "keywords": {"type": "array", "items": {"type": "string"}},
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
        "required": ["title", "summary", "keywords", "image_prompt"],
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
        "Return JSON only, using the emit_semantic_segments tool.\n"
        f"Video title: {video.title}\n"
        f"Video duration: {video.duration:.1f} seconds\n"
        f"Transcript items: {len(transcript)}\n"
        "Target: up to 20 segments. Aim for the high end — every distinct topic, "
        "subtopic, or major shift in the discussion should become its own segment. "
        "Do not collapse multiple topics into one segment just to reduce the count. "
        "Never produce fewer than 3 segments when the transcript has more than 60 items.\n\n"
        "Numbered transcript (one item per line, [index start-end] prefix):\n"
        f"{numbered}\n\n"
        "Rules:\n"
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
    from openai import OpenAI

    client = OpenAI(
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    )
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    return _parse_json(response.choices[0].message.content)


def validate_semantic_segments(
    raw: list[dict],
    video_duration: float,
    *,
    min_segments: int = 3,
    max_segments: int = 20,
    eps: float = 0.5,
) -> list[dict]:
    """Validate a list of LLM-returned {start,end,chapter} dicts.

    Returns the list sorted by start with timestamps clamped to [0, duration].
    Raises LLMGenerationError on any structural problem, including too few or
    too many segments.
    """
    if len(raw) < min_segments:
        raise LLMGenerationError(
            f"Too few segments from LLM: {len(raw)} < {min_segments}"
        )
    if len(raw) > max_segments:
        raise LLMGenerationError(
            f"Too many segments from LLM: {len(raw)} > {max_segments}"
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
    return normalized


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
    max_segments: int = 20,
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
        raw, video.duration, min_segments=min_segments, max_segments=max_segments
    )
    return [
        _materialize_segment(video, item, i + 1, transcript)
        for i, item in enumerate(items)
    ]
