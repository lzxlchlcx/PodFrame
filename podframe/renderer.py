import base64
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from podframe.schema import Result


def _frame_data_uri(frame_rel_path: str, base_dir: Path) -> str:
    """Read a frame image relative to base_dir and return a `data:image/jpeg;base64,...` URI.

    Returns "" when the path is empty or the file is missing.
    """
    if not frame_rel_path:
        return ""
    full_path = base_dir / frame_rel_path
    if not full_path.exists():
        return ""
    encoded = base64.b64encode(full_path.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def render_html(
    result: Result,
    template_path: Path,
    output_path: Path,
    video_output_dir: Path | None = None,
) -> None:
    """Render the local HTML board from a Result object and write it to index.html.

    Frame images are embedded as `data:image/jpeg;base64,...` URIs so the
    resulting index.html is self-contained (no external file references).

    `video_output_dir` is used to resolve the relative `frame` paths on disk
    for reading. It does not appear in the rendered HTML.
    """
    base_dir = video_output_dir or output_path.parent
    environment = Environment(loader=FileSystemLoader(str(template_path.parent)), autoescape=True)
    environment.globals["frame_data_uri"] = lambda rel: _frame_data_uri(rel, base_dir)
    template = environment.get_template(template_path.name)
    output_path.write_text(template.render(result=result), encoding="utf-8")
