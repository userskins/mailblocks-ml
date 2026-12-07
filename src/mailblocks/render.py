import html
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from mailblocks.media import safe_link
from mailblocks.richtext import sanitize_html, text_content
from mailblocks.schemas import Draft
from mailblocks.spacing import normalize_content_layout, plan_spacing

URL = re.compile(r"https?://[^\s<>\"']+")
ENV = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)
SCHOOL_STYLE = {"accent": "#000000", "background": "#f0f1f3", "text": "#202020"}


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


def resolve_layout(value: str, unsubscribe_url: str | None) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(sanitize_html(value), "html.parser")
    for link in soup.select('a[data-mb-unsubscribe="true"]'):
        if unsubscribe_url:
            link["href"] = unsubscribe_url
        else:
            link.attrs.pop("href", None)
    return str(soup)


def render_email(draft: Draft) -> dict[str, str]:
    theme = SCHOOL_STYLE
    design = True
    blocks, plain_parts = [], []
    for block, spacing in zip(draft.blocks, plan_spacing(draft.blocks)):
        style = block.style
        body = sanitize_html(block.rich_html) if block.rich_html else linkify(block.text)
        if block.type == "heading" and not block.rich_html:
            body = linkify(block.text.lstrip("# "))
        items, lead = None, ""
        if block.type == "list" and not block.rich_html:
            lines = [line for line in block.text.splitlines() if line.strip()]
            items = []
            for line in lines:
                if not items and not re.match(r"^\s*(?:[-*•■]|\d+[.)])\s+", line):
                    lead += linkify(line) + "<br>"
                else:
                    items.append(linkify(re.sub(r"^\s*(?:[-*•■]|\d+[.)])\s+", "", line)))
        is_title = style.heading_level == "title"
        font_size = (
            style.font_size or (36 if is_title else 22)
            if block.type == "heading"
            else style.font_size or (14 if block.type == "footer" else 16)
        )
        button_url = block.link_url
        button_label = block.button_label or block.text
        if block.type == "cta" and not button_url:
            match = URL.search(block.text)
            if match:
                try:
                    button_url = safe_link(match.group().rstrip(".,;!?)»"))
                    button_label = (
                        block.button_label
                        or block.text[: match.start()].strip(" :\n")
                        or "Открыть ссылку"
                    )
                except ValueError:
                    pass
        footer = block.type in {"footer", "social"} and design
        blocks.append(
            {
                "block": block,
                "type": block.type,
                "html": body,
                "spacing": spacing,
                "layout": resolve_layout(
                    normalize_content_layout(block.layout_html, spacing["top"], spacing["bottom"])
                    if spacing["controlled"]
                    else block.layout_html,
                    draft.unsubscribe_url,
                )
                if block.layout_html
                else None,
                "items": items,
                "lead": lead,
                "font_size": font_size,
                "line_height": round(font_size * 1.12) if block.type == "heading" else 21,
                "background": style.background
                or ("#000001" if footer or block.type == "banner" and design else "#ffffff"),
                "color": style.color or ("#fffffe" if footer else theme["text"]),
                "button_background": style.button_background or theme["accent"],
                "button_color": style.button_color or "#ffffff",
                "button_url": button_url,
                "button_label": button_label.upper(),
                "ruled_heading": design and block.type == "heading" and not is_title,
            }
        )
        if block.type == "layout":
            plain_parts.append(text_content(block.layout_html or ""))
        else:
            plain_parts.append(text_content(block.rich_html) if block.rich_html else block.text)
            if block.image_url and not block.image_url.startswith("data:"):
                plain_parts.append(block.image_url)
            if block.link_url and block.link_url not in block.text:
                plain_parts.append(block.link_url)
            plain_parts.extend(f"{link.label}: {link.url}" for link in block.social_links)
    from bs4 import BeautifulSoup

    has_catalog_unsubscribe = any(
        BeautifulSoup(b.layout_html or "", "html.parser").select_one(
            'a[data-mb-unsubscribe="true"]'
        )
        for b in draft.blocks
    )
    rendered = ENV.get_template("email.html").render(
        draft=draft,
        blocks=blocks,
        theme=theme,
        design=design,
        has_catalog_unsubscribe=has_catalog_unsubscribe,
    )
    plain = draft.subject + "\n\n" + "\n\n".join(p for p in plain_parts if p)
    if draft.unsubscribe_url:
        plain += "\n\nОтписаться: " + draft.unsubscribe_url
    return {"html": rendered, "text": plain}


def draft_warnings(draft: Draft) -> list[str]:
    warnings = []
    from bs4 import BeautifulSoup

    has_unsubscribe = bool(draft.unsubscribe_url)
    for block in draft.blocks:
        for link in BeautifulSoup(
            block.layout_html or block.rich_html or "", "html.parser"
        ).find_all("a"):
            if re.search(
                r"отпис|отказаться|unsubscribe", link.get_text(" ", strip=True), re.I
            ) and re.match(r"https?://", link.get("href", "")):
                has_unsubscribe = True
    if not has_unsubscribe:
        warnings.append("Добавьте ссылку отписки перед использованием письма.")
    for i, block in enumerate(draft.blocks, 1):
        if block.type == "layout":
            links = BeautifulSoup(block.layout_html or "", "html.parser").find_all("a")
            if any(not a.get("href") and a.get("data-mb-unsubscribe") != "true" for a in links):
                warnings.append(f"Блок {i}: у одной из кнопок или ссылок не указан адрес.")
        if block.type in {"image", "banner"} and not block.image_url:
            warnings.append(f"Блок {i}: добавьте изображение.")
        if block.type in {"button", "cta"} and not block.link_url and not URL.search(block.text):
            warnings.append(f"Блок {i}: у кнопки нет ссылки.")
        if block.type == "social" and not block.social_links:
            warnings.append(f"Блок {i}: добавьте ссылки на соцсети.")
    if any("data:image/" in b.model_dump_json() for b in draft.blocks):
        warnings.append(
            "Есть загруженные изображения. Для переноса используйте ZIP с картинками или EML. Для рассыльного сервиса укажите публичные HTTPS-адреса изображений."
        )
    return warnings
