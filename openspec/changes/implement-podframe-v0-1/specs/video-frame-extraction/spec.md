## ADDED Requirements

### Requirement: Download source video for frame extraction
The system SHALL use `yt-dlp` to download the resolved Bilibili video to a local MP4 path for frame extraction.

#### Scenario: Video download succeeds
- **WHEN** the downloader processes a resolved video
- **THEN** it saves the video file under `data/videos/{bvid}.mp4` and returns that local path

### Requirement: Avoid audio-specific processing
The system SHALL NOT download audio for ASR or perform audio transcription work in v0.1.

#### Scenario: Video is downloaded
- **WHEN** the downloader retrieves source media
- **THEN** the media is used only for frame extraction, not ASR

### Requirement: Extract one frame per segment
The system SHALL use `ffmpeg` to extract one JPG frame for each segment.

#### Scenario: Segment frame is extracted
- **WHEN** frame extraction runs for a segment
- **THEN** the system writes a JPG under `data/outputs/{bvid}/frames/`

### Requirement: Use v0.1 frame timestamp formula
The system SHALL extract each frame at `segment.start + min(5, segment.duration * 0.2)`.

#### Scenario: Segment has a known duration
- **WHEN** the extractor computes the frame timestamp
- **THEN** it uses the v0.1 timestamp formula for that segment

### Requirement: Store relative frame paths on segments
The system SHALL set each segment's `frame` field to a path relative to `index.html`.

#### Scenario: Frame is written for a segment
- **WHEN** the extractor writes `seg_001_120s.jpg` under the frames directory
- **THEN** the segment frame path is `frames/seg_001_120s.jpg`
