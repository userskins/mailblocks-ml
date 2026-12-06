"""Deterministic task-brief syntax; inferred text roles remain the model's job."""

import re

from mailblocks.media import safe_link
from mailblocks.schemas import Block
from mailblocks.segment import segment

FILE = re.compile(r"^(.+\.(?:png|jpe?g|gif|webp|pdf))$", re.I)
LINK = re.compile(r"https?://[^\s<>\"']+")
BUTTON = re.compile(r"^\s*\(кнопка\)\s*(.+)", re.I)


def parse_brief(source: str) -> tuple[dict, list[dict]]:
    metadata, items = {}, []
    for index, paragraph in enumerate(segment(source)):
        rest = []
        for line in paragraph.splitlines():
            match = re.match(r"^\s*(Тема|Прехедер)\s*:\s*(.+)$", line, re.I)
            if match:
                metadata["subject" if match[1].lower() == "тема" else "preheader"] = match[
                    2
                ].strip()
            else:
                rest.append(line)
        text = "\n".join(rest).strip()
        if not text:
            continue
        lines = text.splitlines()
        if any(BUTTON.match(line) for line in lines):
            for line in lines:
                match = BUTTON.match(line)
                if match:
                    caption = match[1].strip()
                    link = LINK.search(caption)
                    props = {
                        "type": "button",
                        "text": caption,
                        "source_index": index,
                        "style": {"align": "center"},
                    }
                    if link:
                        props["link_url"] = safe_link(link.group().rstrip(".,;!?)»"))
                        props["button_label"] = (
                            caption[: link.start()].strip(" :") or "Открыть ссылку"
                        )
                    else:
                        asset = re.match(
                            r"^(.*?\S)\s+((?:[A-ZА-ЯЁ0-9][^\n]*|\S+)\.(?:png|jpe?g|gif|webp|pdf))$",
                            caption,
                        )
                        props["button_label"] = caption
                        if asset:
                            props["button_label"] = asset[1]
                            props["link_asset_name"] = asset[2]
                    items.append({"block": Block(**props)})
                elif line.strip():
                    items.append({"text": line.strip(), "source_index": index})
        elif FILE.match(text) and not LINK.search(text):
            kind = "banner" if re.search(r"баннер|шапк", text, re.I) else "image"
            items.append(
                {
                    "block": Block(
                        type=kind,
                        asset_name=text,
                        source_index=index,
                        style={
                            "align": "center",
                            "background": "#000001" if kind == "banner" else "#ffffff",
                        },
                    )
                }
            )
        else:
            items.append({"text": text, "source_index": index})
    return metadata, items
