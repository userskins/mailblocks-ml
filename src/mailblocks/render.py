import html
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from mailblocks.schemas import Draft

URL = re.compile(r"https?://[^\s<>\"']+")
ENV = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)


def linkify(text: str) -> str:
    result, start = [], 0
    for match in URL.finditer(text):
        url = match.group().rstrip(".,;!?)»")
        end = match.start() + len(url)
        result.append(html.escape(text[start : match.start()]))
        safe = html.escape(url, quote=True)
        result.append(
            f'<a href="{safe}" style="color:inherit;text-decoration:underline">{safe}</a>'
        )
        start = end
    result.append(html.escape(text[start:]))
    return "".join(result).replace("\n", "<br>")


def render_email(draft: Draft) -> dict[str, str]:
    colors = {"university": ("#1746a2", "#f2f5fa"), "editorial": ("#933d26", "#f7f3ed")}
    accent, background = colors[draft.theme]
    blocks = []
    for block in draft.blocks:
        text = block.text
        if block.type == "heading":
            text = text.lstrip("# ")
        items = None
        if block.type == "list":
            items = [
                linkify(re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", line))
                for line in text.splitlines()
                if line.strip()
            ]
        blocks.append({"type": block.type, "html": linkify(text), "items": items})
    rendered = ENV.get_template("email.html").render(
        draft=draft, blocks=blocks, accent=accent, background=background
    )
    plain = f"{draft.subject}\n\n" + "\n\n".join(b.text for b in draft.blocks)
    if draft.unsubscribe_url:
        plain += f"\n\nОтписаться: {draft.unsubscribe_url}"
    return {"html": rendered, "text": plain}
