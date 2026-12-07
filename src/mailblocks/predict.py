import hashlib
import json
import re
from pathlib import Path

import joblib

from mailblocks.brief import parse_brief
from mailblocks.render import linkify
from mailblocks.schemas import Block, ComposeRequest, Draft
from mailblocks.school_shell import with_school_shell


class Predictor:
    def __init__(self, model_path: Path):
        # Only load trusted local artifacts; pickle uploads are never accepted.
        self.pipeline = joblib.load(model_path)
        self.sha256 = hashlib.sha256(model_path.read_bytes()).hexdigest()
        self.metadata = json.loads(model_path.with_suffix(".json").read_text(encoding="utf-8"))
        if self.metadata["artifact_sha256"] != self.sha256:
            raise ValueError("Хеш модели не совпадает с метаданными; повторите обучение")

    def compose(self, request: ComposeRequest) -> dict:
        metadata, items = parse_brief(request.source)
        if not items:
            raise ValueError("После темы и прехедера добавьте содержимое письма")
        if len(items) > 100:
            raise ValueError("Допускается не больше 100 абзацев")
        text_items = [item for item in items if "text" in item]
        predictions = (
            iter(self.pipeline.predict_proba([item["text"] for item in text_items]))
            if text_items
            else iter([])
        )
        blocks = []
        for item in items:
            if "block" in item:
                blocks.append(item["block"])
            else:
                row = next(predictions)
                blocks.append(
                    Block(
                        type=str(self.pipeline.classes_[row.argmax()]),
                        text=item["text"],
                        confidence=round(float(row.max()), 4),
                        source_index=item["source_index"],
                    )
                )
        headings = [b.text.lstrip("# ") for b in blocks if b.type == "heading"]
        first_heading = next((b for b in blocks if b.type == "heading"), None)
        if first_heading:
            first_heading.style.heading_level = "title"
        greeting = next(
            (
                b
                for b in blocks
                if re.match(
                    r"^(?:Привет|Здравствуйте|Добрый день|Друзья|Коллеги)[,!]", b.text, re.I
                )
            ),
            None,
        )
        if greeting and greeting.type not in {"layout", "button", "cta"}:
            end = greeting.text.find("!") + 1
            if end:
                greeting.rich_html = (
                    "<strong>"
                    + linkify(greeting.text[:end])
                    + "</strong>"
                    + linkify(greeting.text[end:])
                )
        intros = [b.text for b in blocks if b.type == "intro"]
        blocks, shell_warnings = with_school_shell(blocks)
        draft = Draft(
            subject=metadata.get("subject", headings[0] if headings else "Черновик рассылки")[:200],
            preheader=metadata.get("preheader", intros[0] if intros else "")[:300],
            brand=request.brand,
            source_text=request.source,
            blocks=blocks,
        )
        warnings = shell_warnings
        if text_items and self.metadata.get("data_kind") == "synthetic":
            warnings.append(
                "Модель обучена на синтетическом учебном корпусе. Проверьте типы текстовых блоков."
            )
        if any(b.confidence is not None and b.confidence < 0.60 for b in blocks):
            warnings.append("Есть блоки с оценкой ниже 0,60: проверьте их типы вручную.")
        if not headings and "subject" not in metadata:
            warnings.append("Заголовок не найден. Укажите тему письма вручную.")
        return {"draft": draft.model_dump(), "warnings": warnings, "model_sha256": self.sha256}
