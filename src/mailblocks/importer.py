"""Import table-email sections without executing source HTML or downloading assets."""

import re

from bs4 import BeautifulSoup

from mailblocks.catalog import prepare_section
from mailblocks.media import safe_link
from mailblocks.richtext import sanitize_html, text_content
from mailblocks.schemas import Block, Draft, ImportRequest


def import_email(request: ImportRequest) -> dict:
    soup = BeautifulSoup(request.html, "html.parser")
    for tag in soup.select("script,style,iframe,object,embed,form"):
        tag.decompose()
    rows = [
        r for r in soup.select('tr[em="block"]') if not r.find_parent("tr", attrs={"em": "block"})
    ]
    if not rows:
        container = soup.body or soup
        rows = [
            node
            for node in container.find_all(recursive=False)
            if getattr(node, "name", None) not in {"head", "title", "meta", "link"}
        ]
    blocks = []
    for index, row in enumerate(rows):
        for cell in row.find_all("td"):
            match = re.search(r"""url\(['"]?(https?://[^'")]+)""", cell.get("style", ""))
            if match:
                try:
                    cell["background"] = safe_link(match[1], image=True)
                except ValueError:
                    pass
        for pixel in row.find_all("img"):
            if str(pixel.get("width")) == "1" or str(pixel.get("height")) == "1":
                pixel.decompose()
        text = row.get_text(" ", strip=True)
        images = row.find_all("img")
        if not text and not images:
            continue
        if row.name == "tr":
            raw = (
                '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tbody>'
                + str(row)
                + "</tbody></table>"
            )
        else:
            raw = str(row)
        cleaned = prepare_section(row) if row.name == "tr" else sanitize_html(raw)
        if not text_content(cleaned) and "<img" not in cleaned:
            continue
        if "footer" in " ".join(row.get("class", [])):
            name = "Подвал: логотипы, контакты и соцсети"
        elif index <= 1 and images and not text:
            name = "Фирменная шапка / баннер"
        elif images and not text:
            name = "Изображение"
        elif re.search(r"font-size\s*:\s*36px", str(row)):
            name = "Большой заголовок"
        elif re.search(r"font-size\s*:\s*22px", str(row)):
            name = "Заголовок / блок новости"
        elif row.find("a") and len(text) < 70:
            name = "Кнопка / ссылка: " + text[:80]
        elif "подпис" in text.lower() or "рассыл" in text.lower() and index > len(rows) - 4:
            name = "Подпись и отписка"
        else:
            name = text[:90]
        blocks.append(
            Block(
                type="layout",
                name=name,
                text=text[:20000],
                layout_html=cleaned,
                source_index=index,
                spacing_mode="original",
            )
        )
    if not blocks:
        raise ValueError("В HTML не найдены текстовые или графические блоки")
    if len(blocks) > 150:
        raise ValueError("В письме больше 150 блоков; импортируйте его частями")
    title = soup.title.get_text(strip=True) if soup.title else "Импортированное письмо"
    # Infer a subject from the original large heading, not from invented copy.
    for block in blocks:
        if block.name == "Большой заголовок":
            title = block.text
            break
    draft = Draft(
        subject=title[:200] or "Импортированное письмо",
        brand="Школа дизайна НИУ ВШЭ",
        blocks=blocks,
    )
    return {
        "draft": draft.model_dump(),
        "model_sha256": None,
        "warnings": [
            "Письмо импортировано из HTML. Текст, ссылки и изображения доступны внутри блоков."
        ],
    }
