"""Deterministic task-brief syntax; inferred text roles remain the model's job."""

import html
import re

from mailblocks.media import safe_link
from mailblocks.schemas import Block
from mailblocks.segment import segment

FILE = re.compile(r"^(.+\.(?:png|jpe?g|gif|webp|pdf))$", re.I)
LINK = re.compile(r"https?://[^\s<>\"']+")
BUTTON = re.compile(r"^\s*(?:\(кнопка\)|кнопка\s*[:,]?)\s*(.+)", re.I)
ACTION = re.compile(
    r"^\s*(Зарегистрироваться|Регистрация|О выставке|О вебинаре|О курсе|Узнать подробности)\s*:?\s*(?:https?://\S+)?\s*$",
    re.I,
)
FACT = re.compile(
    r"^\s*(Когда|Во сколько|Где|Участие|Формат|Старт|Продолжительность|Время|Локация|Дата|Стоимость|Цена|Возраст|Вход)\s*:\s*(.+)$",
    re.I,
)


def button_block(caption: str, index: int) -> Block:
    link = LINK.search(caption)
    props = {"type": "button", "text": caption, "source_index": index, "style": {"align": "center"}}
    if link:
        props["link_url"] = safe_link(link.group().rstrip(".,;!?)»"))
        label = caption[: link.start()].strip(" :") or "Открыть ссылку"
    else:
        asset = re.match(
            r"^(.*?\S)\s+((?:[A-ZА-ЯЁ0-9][^\n]*|\S+)\.(?:png|jpe?g|gif|webp|pdf))$",
            caption,
        )
        label = asset[1] if asset else caption
        if asset:
            props["link_asset_name"] = asset[2]
    if re.fullmatch(r"Регистрация|Зарегистрироваться", label, re.I):
        label = "ЗАРЕГИСТРИРОВАТЬСЯ"
    elif re.fullmatch(r"(?:ссылка\s+)?о выставке", label, re.I):
        label = "О ВЫСТАВКЕ"
        props["style"].update(button_background="#ffffff", button_color="#202020")
    props["button_label"] = label
    return Block(**props)


def facts_block(lines: list[str], index: int) -> Block:
    rows = []
    for line in lines:
        match = FACT.match(line)
        rows.append(f"<li><strong>{html.escape(match[1])}:</strong> {html.escape(match[2])}</li>")
    return Block(
        type="list",
        role="event_facts",
        text="\n".join(lines),
        source_index=index,
        rich_html='<ul style="margin:0;padding-left:22px;list-style-type:square">'
        + "".join(rows)
        + "</ul>",
    )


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
            elif re.match(r"^\s*(ЦА|Согласующий макет|Шаблон)\s*:", line, re.I):
                continue
            elif re.match(r"^\s*Текст\s*:", line, re.I):
                rest.append(re.sub(r"^\s*Текст\s*:\s*", "", line, flags=re.I))
            else:
                rest.append(line)
        text = "\n".join(rest).strip()
        if not text:
            continue
        lines = text.splitlines()
        if any(BUTTON.match(line) or ACTION.match(line) for line in lines):
            for line in lines:
                match = BUTTON.match(line)
                if match or ACTION.match(line):
                    caption = match[1].strip() if match else line.strip()
                    items.append({"block": button_block(caption, index)})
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
        elif all(FACT.match(line) for line in lines):
            items.append({"block": facts_block(lines, index)})
        else:
            if any(re.match(r"^\s*(?:[-*•■]|\d+[.)])\s+", line) for line in lines):
                items.append({"text": text, "source_index": index})
            else:
                items.extend(
                    {"text": line.strip(), "source_index": index} for line in lines if line.strip()
                )
    # Adjacent facts belong to one event, even when separated by blank lines.
    merged = []
    for item in items:
        if "text" in item and all(FACT.match(line) for line in item["text"].splitlines()):
            item = {"block": facts_block(item["text"].splitlines(), item["source_index"])}
        block = item.get("block")
        previous = merged[-1].get("block") if merged else None
        if block and previous and block.role == previous.role == "event_facts":
            merged[-1] = {
                "block": facts_block(
                    (previous.text + "\n" + block.text).splitlines(),
                    previous.source_index,
                )
            }
        else:
            merged.append(item)
    if "preheader" in metadata:
        metadata["preheader"] = re.sub(r"[\u00a0\u202f\u2007]", " ", metadata["preheader"])
    return metadata, merged
