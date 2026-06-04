import json
from pathlib import Path

import pytest

from podframe import bilibili, prompt_generator, segmenter, storage
from podframe.schema import ImagePrompt, Result, Segment, TranscriptItem, Video
from podframe.subtitle import SubtitleNotFoundError, normalize_subtitle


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
        keywords=["k"],
        transcript="text",
        frame="frames/seg_001_0s.jpg",
        image_prompt=image_prompt,
        bilibili_jump_url="https://www.bilibili.com/video/BV1234567890?t=0",
    )
    result = Result(video=video, segments=[segment])

    payload = json.loads(result.model_dump_json())
    assert payload["video"]["source"] == "bilibili"
    assert payload["segments"][0]["image_prompt"]["visual_type"] == "editorial illustration"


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


def test_validate_semantic_segments_rejects_too_many() -> None:
    raw = [
        {"start": float(i * 10), "end": float((i + 1) * 10), "chapter": f"c{i}"}
        for i in range(25)
    ]
    with pytest.raises(prompt_generator.LLMGenerationError):
        prompt_generator.validate_semantic_segments(
            raw, video_duration=300.0, max_segments=20
        )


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
