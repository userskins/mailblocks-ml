"""The 38 supplied School of Design sections, with stable local IDs."""

import json
import os
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString

from mailblocks.media import safe_link
from mailblocks.richtext import sanitize_html, text_content
from mailblocks.schemas import Block

CATALOG_META = [
    ("Шапки", "Баннер Детской школы дизайна"),
    ("Шапки", "Баннер Креативного хаба"),
    ("Шапки", "Баннер на всю ширину"),
    ("Текст", "Подпись автора изображения"),
    ("Шапки", "Фирменная шапка Школы дизайна"),
    ("Служебные", "Отписка Школы дизайна"),
    ("Текст", "Основной текст"),
    ("Служебные", "Отписка Института креативных индустрий"),
    ("Текст", "Заголовок раздела с линиями"),
    ("Текст", "Кредит изображения · второй вариант"),
    ("Изображения", "Изображение с полями"),
    ("Текст", "Большой заголовок письма"),
    ("Списки", "Когда, где и условия участия"),
    ("Списки", "Простой маркированный список"),
    ("Списки", "Список с заголовком"),
    ("Списки", "Развёрнутые параметры события"),
    ("Списки", "Список с описаниями пунктов"),
    ("Списки", "Список с заголовком и описаниями"),
    ("Кнопки", "Две кнопки: о вебинаре / о курсе"),
    ("Кнопки", "Кнопка «Узнать подробности»"),
    ("Кнопки", "Кнопка «Регистрация»"),
    ("Служебные", "Оценка письма"),
    ("Служебные", "Служебный отступ"),
    ("Служебные", "Разделитель"),
    ("Подвалы", "Аспирантская школа · Пантелеевская"),
    ("Подвалы", "Корпоративное направление"),
    ("Подвалы", "Москва · контакты двух сотрудников"),
    ("Подвалы", "Санкт-Петербург · контакты"),
    ("Подвалы", "Москва · контакты и MAX"),
    ("Подвалы", "HSE Art and Design School International"),
    ("Подвалы", "Креативный хаб / Creative Hub"),
    ("Подвалы", "Москва · поступление и общие вопросы"),
    ("Подвалы", "Нижний Новгород"),
    ("Подвалы", "Москва · компактный"),
    ("Подвалы", "Москва · поступление с добавочным"),
    ("Подвалы", "Санкт-Петербург · расширенный"),
    ("Составные", "УНИК+ и Детская школа дизайна"),
    ("Составные", "Что такое Креативный хаб"),
]


def prepare_section(row) -> str:
    import re

    for cell in row.find_all("td"):
        match = re.search(r"""url\(['"]?(https?://[^'")]+)""", cell.get("style", ""))
        if match:
            try:
                cell["background"] = safe_link(match[1], image=True)
            except ValueError:
                pass
    for link in row.find_all("a"):
        href = link.get("href", "").strip()
        if href == "{{UnsubscribeUrl}}":
            link["data-mb-unsubscribe"] = "true"
            del link["href"]
        elif href.startswith("t.me/"):
            link["href"] = "https://" + href
        elif re.fullmatch(r"\+\d{7,15}", href):
            link["href"] = "tel:" + href
    raw = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tbody>'
        + str(row)
        + "</tbody></table>"
    )
    return sanitize_html(raw)


def extract_catalog(source: str, *, anonymize: bool = False) -> list[dict]:
    soup = BeautifulSoup(source, "html.parser")
    rows = [
        r for r in soup.select('tr[em="block"]') if not r.find_parent("tr", attrs={"em": "block"})
    ]
    if len(rows) != len(CATALOG_META):
        raise ValueError(f"Ожидалось 38 блоков каталога, найдено {len(rows)}")
    result = []
    for index, (row, (category, name)) in enumerate(zip(rows, CATALOG_META), 1):
        cleaned = prepare_section(row)
        if anonymize:
            fragment = BeautifulSoup(cleaned, "html.parser")
            for link in fragment.find_all("a"):
                link.attrs.pop("href", None)
            for node in list(fragment.find_all(string=True)):
                if (
                    isinstance(node, NavigableString)
                    and node.strip()
                    and node.strip() not in {"■", "•"}
                ):
                    parent = node.parent
                    value = (
                        "Текст кнопки"
                        if parent.name == "a" and category == "Кнопки"
                        else (
                            "Контакты Школы дизайна"
                            if category == "Подвалы"
                            else (
                                "© Автор изображения"
                                if "автора" in name or "Кредит" in name
                                else "Текст блока"
                            )
                        )
                    )
                    node.replace_with(value)
            cleaned = sanitize_html(str(fragment))
        identifier = f"shd-{index:03d}"
        block = Block(
            type="layout",
            name=name,
            text=text_content(cleaned)[:20000],
            layout_html=cleaned,
            catalog_id=identifier,
        )
        result.append(
            {
                "id": identifier,
                "name": name,
                "category": category,
                "order": index,
                "block": block.model_dump(),
            }
        )
    return result


def load_catalog() -> tuple[list[dict], str]:
    private = Path(os.environ.get("MAILBLOCKS_CATALOG_PATH", "data/private/block-catalog.html"))
    if private.is_file():
        return extract_catalog(private.read_text(encoding="utf-8-sig")), "local"
    public = Path(__file__).parent / "catalog" / "design-school.json"
    return json.loads(public.read_text(encoding="utf-8"))["entries"], "sample"
