## ADDED Requirements

### Requirement: Generate segment display content
The system SHALL generate a Chinese title, Chinese summary, and 3 to 6 keywords for each segment from its transcript.

#### Scenario: Segment transcript is available
- **WHEN** content generation runs for a segment with transcript text
- **THEN** the segment receives a title, summary, and keyword list

### Requirement: Generate structured image prompt
The system SHALL generate an `image_prompt` object containing `visual_type`, `main_subject`, `scene`, `style`, `mood`, `avoid`, and `prompt`.

#### Scenario: Segment content is generated
- **WHEN** the LLM returns image prompt content for a segment
- **THEN** the system stores all required image prompt fields on that segment

### Requirement: Require parseable JSON from LLM
The system SHALL request and parse JSON content from the configured LLM provider.

#### Scenario: LLM response is valid JSON
- **WHEN** the LLM returns valid JSON matching the expected segment-content shape
- **THEN** the system applies the generated fields to the segment

#### Scenario: LLM response is not parseable JSON
- **WHEN** the LLM returns content that cannot be parsed as the expected JSON object
- **THEN** the system fails with a clear content-generation error

### Requirement: Do not generate real images
The system SHALL NOT call image generation models or create AI-generated images in v0.1.

#### Scenario: Image prompt is generated
- **WHEN** the segment receives an image prompt
- **THEN** no image generation API is called
