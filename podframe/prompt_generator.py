from __future__ import annotations

import json
import os

from podframe.schema import ImagePrompt, Segment, Video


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


def _messages_create_tooled(client, model: str, prompt: str):
    return client.messages.create(
        model=model,
        max_tokens=2000,
        tools=[_SEGMENT_TOOL],
        tool_choice={"type": "tool", "name": _SEGMENT_TOOL["name"]},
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
