from pathlib import Path

from podframe.schema import Result


class OutputPaths:
    def __init__(self, root: Path, bvid: str) -> None:
        self.root = root
        self.bvid = bvid
        self.video_output_dir = root / bvid
        self.frames_dir = self.video_output_dir / "frames"
        self.raw_dir = self.video_output_dir / "raw"
        self.result_json = self.video_output_dir / "result.json"
        self.index_html = self.video_output_dir / "index.html"
        self.segments_plan_json = self.video_output_dir / "segments_plan.json"
        self.segments_content_json = self.video_output_dir / "segments_content.json"


def prepare_output_paths(output_root: Path, bvid: str) -> OutputPaths:
    """Create and return the output directories for one Bilibili video."""
    paths = OutputPaths(output_root, bvid)
    paths.frames_dir.mkdir(parents=True, exist_ok=True)
    paths.raw_dir.mkdir(parents=True, exist_ok=True)
    return paths


def write_result_json(result: Result, path: Path) -> None:
    """Write the final Result object to result.json."""
    path.write_text(result.model_dump_json(indent=2), encoding="utf-8")


def write_raw_json(data: object, path: Path) -> None:
    """Write raw metadata or subtitle payloads for debugging."""
    import json

    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
