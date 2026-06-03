## ADDED Requirements

### Requirement: CLI accepts a Bilibili video URL
The system SHALL provide a local CLI entrypoint that accepts one Bilibili video URL and starts the PodFrame v0.1 pipeline.

#### Scenario: User runs CLI with URL
- **WHEN** the user runs `python app.py <bilibili_url>`
- **THEN** the system starts processing that URL through the v0.1 pipeline

#### Scenario: User omits URL
- **WHEN** the user runs the CLI without a Bilibili URL
- **THEN** the system displays a clear usage or argument error

### Requirement: CLI supports v0.1 options
The system SHALL support options for output directory, segment window length, and LLM provider.

#### Scenario: User passes optional settings
- **WHEN** the user passes `--output-dir`, `--segment-seconds`, or `--llm-provider`
- **THEN** the system applies those values to the pipeline configuration

### Requirement: CLI reports generated artifact paths
The system SHALL print the generated `result.json`, `index.html`, and `frames/` paths after a successful run.

#### Scenario: Pipeline completes successfully
- **WHEN** the pipeline finishes generating all v0.1 artifacts
- **THEN** the CLI prints the output paths for the result JSON, HTML board, and frames directory

### Requirement: CLI reports clear failures
The system SHALL display clear error messages for pipeline failures.

#### Scenario: Pipeline raises a v0.1 error
- **WHEN** the pipeline fails because a supported precondition is not met
- **THEN** the CLI prints an error message that explains the failure
