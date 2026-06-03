## ADDED Requirements

### Requirement: Write stable result JSON
The system SHALL write `result.json` containing `video`, `transcript`, and `segments` fields under `data/outputs/{bvid}/`.

#### Scenario: Pipeline data is complete
- **WHEN** video metadata, transcript, and segments are available
- **THEN** the system writes them to `data/outputs/{bvid}/result.json`

### Requirement: Create output directory structure
The system SHALL create `data/outputs/{bvid}/`, `frames/`, and `raw/` directories for each processed video.

#### Scenario: Pipeline starts for a resolved BVID
- **WHEN** storage prepares the output directory
- **THEN** the required output, frames, and raw directories exist

### Requirement: Render local HTML board
The system SHALL render `index.html` using a Jinja2 template and the final result data.

#### Scenario: Result data is available
- **WHEN** rendering runs
- **THEN** the system writes `data/outputs/{bvid}/index.html`

### Requirement: HTML board displays segment cards
The HTML board SHALL display each segment's timestamp, frame, title, summary, keywords, image prompt, and Bilibili jump link.

#### Scenario: Board is opened locally
- **WHEN** a user opens `index.html` from the local filesystem
- **THEN** the board displays all generated segment cards with relative frame images

### Requirement: Timestamp links jump to source video time
The HTML board SHALL link each segment to the original Bilibili video at the segment's start time.

#### Scenario: User clicks a segment jump link
- **WHEN** a user follows a segment's Bilibili jump link
- **THEN** the link targets the original video URL with the segment start timestamp
