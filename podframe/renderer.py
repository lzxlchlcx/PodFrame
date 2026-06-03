from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from podframe.schema import Result


def render_html(result: Result, template_path: Path, output_path: Path) -> None:
    """Render the local HTML board from a Result object and write it to index.html."""
    environment = Environment(loader=FileSystemLoader(str(template_path.parent)), autoescape=True)
    template = environment.get_template(template_path.name)
    output_path.write_text(template.render(result=result), encoding="utf-8")
