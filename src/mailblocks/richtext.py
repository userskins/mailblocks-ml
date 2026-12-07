"""Sanitize email fragments, including imported table layouts."""

import re

import nh3
from bs4 import BeautifulSoup

from mailblocks.media import image_url

TAGS = {
    "a",
    "b",
    "strong",
    "i",
    "em",
    "u",
    "s",
    "span",
    "br",
    "p",
    "div",
    "ul",
    "ol",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
    "blockquote",
    "sup",
    "sub",
    "table",
    "tbody",
    "thead",
    "tfoot",
    "tr",
    "td",
    "th",
    "img",
    "hr",
}
STYLES = {
    "list-style-type",
    "color",
    "background-color",
    "font-family",
    "font-size",
    "font-weight",
    "font-style",
    "line-height",
    "text-decoration",
    "text-align",
    "text-transform",
    "vertical-align",
    "white-space",
    "word-break",
    "overflow-wrap",
    "display",
    "width",
    "max-width",
    "min-width",
    "height",
    "max-height",
    "min-height",
    "padding",
    "padding-top",
    "padding-right",
    "padding-bottom",
    "padding-left",
    "margin",
    "margin-top",
    "margin-right",
    "margin-bottom",
    "margin-left",
    "border",
    "border-top",
    "border-right",
    "border-bottom",
    "border-left",
    "border-color",
    "border-width",
    "border-style",
    "border-collapse",
    "border-top-width",
    "border-bottom-width",
    "border-top-style",
    "border-bottom-style",
    "border-radius",
    "border-top-left-radius",
    "border-top-right-radius",
    "border-bottom-left-radius",
    "border-bottom-right-radius",
    "letter-spacing",
}


def filter_attribute(tag: str, attr: str, value: str) -> str | None:
    if attr == "data-mb-unsubscribe":
        return "true" if value == "true" else None
    if attr in {"href", "src", "background"}:
        value = value.strip()
        if attr == "src" and value.startswith("data:"):
            try:
                return image_url(value)
            except ValueError:
                return None
        allowed = (
            ("https://", "http://")
            if attr != "href"
            else ("https://", "http://", "mailto:", "tel:")
        )
        if not value.lower().startswith(allowed):
            return None
    if attr == "style":
        # External CSS, CSS URLs, positioning and behavior are never imported.
        value = re.sub(
            r"[^;]*(?:url\s*\(|expression\s*\(|behavior\s*:)[^;]*;?", "", value, flags=re.I
        )
    if attr == "class":
        return " ".join(c for c in value.split() if re.fullmatch(r"em-[a-zA-Z0-9_-]+", c))
    return value


def sanitize_html(value: str) -> str:
    return nh3.clean(
        value,
        tags=TAGS,
        clean_content_tags={
            "script",
            "style",
            "iframe",
            "object",
            "embed",
            "form",
            "svg",
            "math",
            "template",
        },
        attributes={
            "*": {"style", "class", "align", "valign"},
            "a": {"href", "title", "target", "data-mb-unsubscribe"},
            "img": {"src", "alt", "width", "height", "border"},
            "table": {"width", "height", "cellpadding", "cellspacing", "border", "role", "bgcolor"},
            "td": {"width", "height", "colspan", "rowspan", "bgcolor", "background"},
            "th": {"width", "colspan", "rowspan", "bgcolor"},
        },
        attribute_filter=filter_attribute,
        url_schemes={"https", "http", "mailto", "tel"},
        url_relative="deny",
        filter_style_properties=STYLES,
        link_rel="noopener noreferrer",
        strip_comments=True,
    )


def text_content(value: str) -> str:
    soup = BeautifulSoup(value, "html.parser")
    for node in soup.select("br"):
        node.replace_with("\n")
    return soup.get_text(" ", strip=True)
