## ADDED Requirements

### Requirement: Normalize subtitle items
The system SHALL convert official subtitle entries into transcript items with `start`, `end`, and `text` fields.

#### Scenario: Official subtitle body is available
- **WHEN** the subtitle module receives official subtitle entries
- **THEN** it returns a list of normalized transcript items with cleaned text

### Requirement: Split transcript by fixed time windows
The system SHALL split transcript items into fixed-time segments using a default window of 90 seconds unless configured otherwise.

#### Scenario: Transcript spans multiple windows
- **WHEN** transcript items cover more than one segment window
- **THEN** the system creates one segment per fixed window containing the transcript text in that window

### Requirement: Generate stable segment identifiers
The system SHALL assign segment IDs in the format `seg_001`, `seg_002`, and so on.

#### Scenario: Multiple segments are created
- **WHEN** the segmenter creates ordered segments
- **THEN** each segment receives a zero-padded sequential ID

### Requirement: Populate segment timing and transcript text
The system SHALL populate each segment's `start`, `end`, and merged `transcript` fields.

#### Scenario: Segment contains subtitle items
- **WHEN** subtitle items fall within a segment window
- **THEN** the segment transcript contains their cleaned text in chronological order

### Requirement: Generate Bilibili timestamp jump links
The system SHALL generate a `bilibili_jump_url` for each segment pointing to the original video at the segment start time.

#### Scenario: Segment start is known
- **WHEN** a segment is created for a Bilibili video
- **THEN** its jump URL includes the BVID and `t=<segment_start_seconds>`
