import json
from pathlib import Path

import pytest

from podframe import bilibili, prompt_generator, segmenter, storage
from podframe.schema import ImagePrompt, Result, Segment, SegmentInsight, TranscriptItem, Video
from podframe.subtitle import (
    SubtitleNotFoundError,
    _ensure_coverage,
    _parse_srt,
    normalize_subtitle,
)


def _video(**overrides: object) -> Video:
    base = {
        "url": "https://www.bilibili.com/video/BV1234567890",
        "bvid": "BV1234567890",
        "title": "Test Video",
        "duration": 200,
    }
    base.update(overrides)
    return Video(**base)


def test_schema_round_trip() -> None:
    video = _video()
    transcript = [TranscriptItem(start=0.0, end=1.0, text="hello")]
    image_prompt = ImagePrompt(
        visual_type="editorial illustration",
        main_subject="subject",
        scene="scene",
        style="style",
        mood="mood",
        avoid="text",
        prompt="prompt",
    )
    segment = Segment(
        id="seg_001",
        start=0.0,
        end=90.0,
        title="t",
        summary="s",
        transcript="text",
        frame="frames/seg_001_0s.jpg",
        insights=SegmentInsight(
            concept="concept", explanation="explains the concept", image_prompt=image_prompt
        ),
        bilibili_jump_url="https://www.bilibili.com/video/BV1234567890?t=0",
    )
    result = Result(
        video=video,
        segments=[segment],
        global_summary="global",
        global_keywords=["kw"],
    )

    payload = json.loads(result.model_dump_json())
    assert payload["video"]["source"] == "bilibili"
    assert payload["global_summary"] == "global"
    assert payload["global_keywords"] == ["kw"]
    assert payload["segments"][0]["insights"]["concept"] == "concept"
    assert payload["segments"][0]["insights"]["explanation"] == "explains the concept"
    assert payload["segments"][0]["insights"]["image_prompt"]["visual_type"] == "editorial illustration"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.bilibili.com/video/BV1YR5E6EE9o", "BV1YR5E6EE9o"),
        ("https://www.bilibili.com/video/BV1YR5E6EE9o/?spm_id_from=333.337.search-card.all.click", "BV1YR5E6EE9o"),
    ],
)
def test_extract_bvid(url: str, expected: str) -> None:
    assert bilibili.extract_bvid(url) == expected


def test_normalize_subtitle_items() -> None:
    raw = {
        "body": [
            {"from": 0.0, "to": 1.2, "content": " Hello "},
            {"from": 1.2, "to": 2.4, "content": "World"},
        ]
    }
    transcript = normalize_subtitle(raw)
    assert [(item.start, item.end, item.text) for item in transcript] == [(0.0, 1.2, "Hello"), (1.2, 2.4, "World")]


def test_normalize_subtitle_rejects_missing_body() -> None:
    with pytest.raises(SubtitleNotFoundError):
        normalize_subtitle({})


def test_ensure_coverage_passes_when_transcript_reaches_end() -> None:
    transcript = [
        TranscriptItem(start=0.0, end=10.0, text="a"),
        TranscriptItem(start=90.0, end=180.0, text="b"),
    ]
    _ensure_coverage(transcript, duration=200.0)


def test_ensure_coverage_rejects_low_coverage() -> None:
    transcript = [TranscriptItem(start=0.0, end=260.0, text="a")]
    with pytest.raises(SubtitleNotFoundError, match="Subtitle covers only"):
        _ensure_coverage(transcript, duration=3867.0)


def test_parse_srt_extracts_timestamps_and_text() -> None:
    srt = (
        "1\n"
        "00:00:00,000 --> 00:00:02,360\n"
        "我其实很怕\n"
        "\n"
        "2\n"
        "00:01:30,500 --> 00:01:32,750\n"
        "第二段\n"
    )
    body = _parse_srt(srt)
    assert len(body) == 2
    assert body[0] == {"from": 0.0, "to": 2.36, "content": "我其实很怕"}
    assert body[1]["from"] == pytest.approx(90.5)
    assert body[1]["to"] == pytest.approx(92.75)


def test_parse_srt_tolerates_missing_index_and_dot_separator() -> None:
    srt = "00:00:00.000 --> 00:00:01.500\nhello\n"
    body = _parse_srt(srt)
    assert body == [{"from": 0.0, "to": 1.5, "content": "hello"}]


def test_parse_srt_skips_malformed_blocks() -> None:
    srt = (
        "garbage block\n"
        "\n"
        "1\n"
        "00:00:00,000 --> 00:00:01,000\n"
        "kept\n"
    )
    body = _parse_srt(srt)
    assert body == [{"from": 0.0, "to": 1.0, "content": "kept"}]


def test_split_transcript_windows() -> None:
    video = _video(duration=200)
    transcript = [
        TranscriptItem(start=0.0, end=1.0, text="A"),
        TranscriptItem(start=89.0, end=91.0, text="B"),
        TranscriptItem(start=180.0, end=199.0, text="C"),
    ]
    segments = segmenter.split_transcript(video, transcript, segment_seconds=90)

    assert [segment.id for segment in segments] == ["seg_001", "seg_002", "seg_003"]
    assert segments[0].transcript == "AB"
    assert segments[0].bilibili_jump_url.endswith("?t=0")
    assert segments[1].transcript == "B"
    assert segments[2].transcript == "C"


def test_prepare_output_paths_creates_directories(tmp_path: Path) -> None:
    paths = storage.prepare_output_paths(tmp_path, "BV1234567890")
    assert paths.frames_dir.is_dir()
    assert paths.raw_dir.is_dir()


def test_write_result_json(tmp_path: Path) -> None:
    result = Result(video=_video(), segments=[])
    path = tmp_path / "result.json"
    storage.write_result_json(result, path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["video"]["bvid"] == "BV1234567890"


# --- Semantic segmentation: validation ---


def test_validate_semantic_segments_ok() -> None:
    raw = [
        {"start": 0.0, "end": 90.0, "chapter": "竞争与逃逸"},
        {"start": 90.0, "end": 210.0, "chapter": "Pre-train 没有到头"},
        {"start": 210.0, "end": 300.0, "chapter": "Coding 的爆发"},
    ]
    out = prompt_generator.validate_semantic_segments(raw, video_duration=300.0)
    assert [o["chapter"] for o in out] == [
        "竞争与逃逸",
        "Pre-train 没有到头",
        "Coding 的爆发",
    ]


def test_validate_semantic_segments_rejects_too_few() -> None:
    with pytest.raises(prompt_generator.LLMGenerationError):
        prompt_generator.validate_semantic_segments(
            [{"start": 0.0, "end": 10.0, "chapter": "x"}],
            video_duration=300.0,
            min_segments=3,
        )


def test_validate_semantic_segments_rejects_overlap() -> None:
    with pytest.raises(prompt_generator.LLMGenerationError):
        prompt_generator.validate_semantic_segments(
            [
                {"start": 0.0, "end": 50.0, "chapter": "a"},
                {"start": 40.0, "end": 90.0, "chapter": "b"},
                {"start": 90.0, "end": 150.0, "chapter": "c"},
            ],
            video_duration=300.0,
        )


def test_validate_semantic_segments_rejects_out_of_range() -> None:
    with pytest.raises(prompt_generator.LLMGenerationError):
        prompt_generator.validate_semantic_segments(
            [
                {"start": 0.0, "end": 90.0, "chapter": "a"},
                {"start": 90.0, "end": 9999.0, "chapter": "b"},
                {"start": 9999.0, "end": 10000.0, "chapter": "c"},
            ],
            video_duration=300.0,
        )


def test_validate_semantic_segments_no_upper_bound() -> None:
    """The prompt is the source of truth for max segments; the validator only
    enforces the lower bound. This guards against re-introducing a hard cap."""
    raw = [
        {"start": float(i * 10), "end": float((i + 1) * 10), "chapter": f"c{i}"}
        for i in range(25)
    ]
    out = prompt_generator.validate_semantic_segments(raw, video_duration=300.0)
    assert len(out) == 25


def test_validate_semantic_segments_splits_oversized() -> None:
    """Segments exceeding max_segment_duration are force-split at midpoint."""
    raw = [
        {"start": 0.0, "end": 1800.0, "chapter": "long"},
    ]
    out = prompt_generator.validate_semantic_segments(
        raw, video_duration=1800.0, min_segments=1, max_segment_duration=600.0
    )
    assert len(out) == 4
    assert out[0]["start"] == 0.0
    assert out[-1]["end"] == 1800.0
    assert all(seg["end"] - seg["start"] <= 601.0 for seg in out)


# --- build_prompt now embeds chapter ---


def test_build_prompt_includes_chapter_when_set() -> None:
    seg = Segment(
        id="seg_001",
        start=0.0,
        end=90.0,
        transcript="x",
        bilibili_jump_url="https://www.bilibili.com/video/BV1234567890?t=0",
        chapter="竞争与逃逸",
    )
    prompt = prompt_generator.build_prompt(_video(), seg)
    assert "竞争与逃逸" in prompt
    assert "Segment chapter (central idea, from semantic segmentation):" in prompt
    assert "insights" in prompt
    assert "concept" in prompt
    assert "explanation" in prompt
    assert "干了B" in prompt or "A干B" in prompt or "cause/effect" in prompt
    assert "NARRATIVE DENSITY" in prompt
    assert "without re-reading" in prompt or "without rereading" in prompt
    assert '"keywords"' not in prompt


def test_build_prompt_handles_missing_chapter() -> None:
    seg = Segment(
        id="seg_001",
        start=0.0,
        end=90.0,
        transcript="x",
        bilibili_jump_url="https://www.bilibili.com/video/BV1234567890?t=0",
    )
    prompt = prompt_generator.build_prompt(_video(), seg)
    assert "Segment chapter: (not provided)" in prompt
    assert "insights" in prompt
    assert "explanation" in prompt
    assert "NARRATIVE DENSITY" in prompt
    assert '"keywords"' not in prompt


def test_semantic_segmentation_prompt_includes_field_example() -> None:
    transcript = [TranscriptItem(start=0.0, end=1.0, text="x")]
    prompt = prompt_generator.build_semantic_segmentation_prompt(_video(duration=200), transcript)
    assert '"start"' in prompt and '"end"' in prompt and '"chapter"' in prompt
    assert "EXACTLY: start, end, chapter" in prompt


def test_semantic_segmentation_prompt_does_not_reference_tool() -> None:
    """The prompt is consumed by remote LLMs (deepseek/openai) that have no tools.

    Mentioning a tool name is misleading — they may invent field names that
    look like a tool-call shape (e.g. start_time) rather than the literal
    {start, end, chapter} we need.
    """
    transcript = [TranscriptItem(start=0.0, end=1.0, text="x")]
    prompt = prompt_generator.build_semantic_segmentation_prompt(_video(), transcript)
    assert "tool" not in prompt.lower()


# --- Global summary prompt ---


def test_build_global_summary_prompt_includes_chapters() -> None:
    seg1 = Segment(
        id="seg_001",
        start=0.0,
        end=90.0,
        transcript="x",
        summary="first summary",
        chapter="chapter one",
        bilibili_jump_url="https://www.bilibili.com/video/BV1234567890?t=0",
    )
    seg2 = Segment(
        id="seg_002",
        start=90.0,
        end=200.0,
        transcript="y",
        summary="second summary",
        chapter="chapter two",
        bilibili_jump_url="https://www.bilibili.com/video/BV1234567890?t=90",
    )
    prompt = prompt_generator.build_global_summary_prompt(_video(duration=200), [seg1, seg2])
    assert "chapter one" in prompt
    assert "chapter two" in prompt
    assert "first summary" in prompt
    assert "second summary" in prompt
    assert '"summary"' in prompt and '"keywords"' in prompt
    assert "EXACTLY: summary, keywords" in prompt


# --- Segment insights optionality ---


def test_segment_insights_optional_in_schema() -> None:
    """Segments without a knowledge payload round-trip with insights=None."""
    seg_none = Segment(
        id="seg_001",
        start=0.0,
        end=10.0,
        transcript="x",
        bilibili_jump_url="https://www.bilibili.com/video/BV1234567890?t=0",
    )
    payload = json.loads(seg_none.model_dump_json())
    assert payload["insights"] is None

    image_prompt = ImagePrompt(
        visual_type="v",
        main_subject="m",
        scene="s",
        style="x",
        mood="m",
        avoid="a",
        prompt="p",
    )
    seg_with = seg_none.model_copy(
        update={
            "insights": SegmentInsight(
                concept="c", explanation="explains c", image_prompt=image_prompt
            )
        }
    )
    payload2 = json.loads(seg_with.model_dump_json())
    assert payload2["insights"] == {
        "concept": "c",
        "explanation": "explains c",
        "image_prompt": {
            "visual_type": "v",
            "main_subject": "m",
            "scene": "s",
            "style": "x",
            "mood": "m",
            "avoid": "a",
            "prompt": "p",
        },
    }


def test_parse_segment_insights_rejects_empty_explanation() -> None:
    """`explanation` is required when `insights` is non-null."""
    with pytest.raises(prompt_generator.LLMGenerationError, match="explanation"):
        prompt_generator.parse_segment_insights(
            {
                "concept": "c",
                "explanation": "   ",
                "image_prompt": {
                    "visual_type": "v",
                    "main_subject": "m",
                    "scene": "s",
                    "style": "x",
                    "mood": "m",
                    "avoid": "a",
                    "prompt": "p",
                },
            }
        )
