from typing import Literal

from pydantic import BaseModel, Field


class Video(BaseModel):
    url: str
    bvid: str
    aid: int | None = None
    cid: int | None = None
    title: str
    duration: float
    cover: str | None = None
    source: Literal["bilibili"] = "bilibili"


class TranscriptItem(BaseModel):
    start: float
    end: float
    text: str


class ImagePrompt(BaseModel):
    visual_type: str
    main_subject: str
    scene: str
    style: str
    mood: str
    avoid: str
    prompt: str


class SegmentInsight(BaseModel):
    concept: str
    explanation: str
    image_prompt: ImagePrompt


class Segment(BaseModel):
    id: str
    start: float
    end: float
    title: str = ""
    summary: str = ""
    transcript: str
    frame: str = ""
    insights: SegmentInsight | None = None
    bilibili_jump_url: str
    chapter: str = ""


class Result(BaseModel):
    video: Video
    segments: list[Segment]
    global_summary: str = ""
    global_keywords: list[str] = Field(default_factory=list)
