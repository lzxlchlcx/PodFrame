## ADDED Requirements

### Requirement: Resolve standard Bilibili video metadata
The system SHALL resolve a standard Bilibili video URL into v0.1 video metadata containing URL, BVID, AID, CID, title, duration, cover, and source.

#### Scenario: Standard Bilibili video URL is provided
- **WHEN** the pipeline receives a standard Bilibili video URL
- **THEN** the system returns a video object with `source` set to `bilibili` and the required metadata fields populated

### Requirement: Extract BVID from supported URLs
The system SHALL extract the BVID from supported standard Bilibili video links.

#### Scenario: URL includes query parameters
- **WHEN** the input URL contains a BVID and extra query parameters
- **THEN** the system extracts the BVID and ignores unrelated query parameters for identity resolution

### Requirement: Persist raw metadata
The system SHALL save the raw Bilibili metadata response under the output directory's `raw/metadata.json` file.

#### Scenario: Metadata is fetched
- **WHEN** the system receives raw metadata from Bilibili
- **THEN** the system writes that raw metadata to `data/outputs/{bvid}/raw/metadata.json`

### Requirement: Fetch official subtitles only
The system SHALL fetch official Bilibili subtitles for the resolved video and SHALL NOT use ASR fallback.

#### Scenario: Official subtitles exist
- **WHEN** the resolved video has official subtitles
- **THEN** the system downloads subtitle content for normalization

#### Scenario: Official subtitles are missing
- **WHEN** the resolved video has no official subtitles
- **THEN** the system fails with `This video has no official subtitles. PodFrame v0.1 only supports Bilibili videos with official subtitles.`

### Requirement: Persist raw subtitle data
The system SHALL save the raw official subtitle data under the output directory's `raw/subtitle.json` file.

#### Scenario: Subtitle data is downloaded
- **WHEN** the system receives official subtitle data
- **THEN** the system writes that raw data to `data/outputs/{bvid}/raw/subtitle.json`
