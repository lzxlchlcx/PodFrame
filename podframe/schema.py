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


class Segment(BaseModel):
    id: str
    start: float
    end: float
    title: str = ""
    summary: str = ""
    keywords: list[str] = Field(default_factory=list)
    transcript: str
    frame: str = ""
    image_prompt: ImagePrompt | None = None
    bilibili_jump_url: str
    chapter: str = ""


class Result(BaseModel):
    video: Video
    transcript: list[TranscriptItem]
    segments: list[Segment]
