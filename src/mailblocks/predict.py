import hashlib
import json
from pathlib import Path

import joblib

from mailblocks.schemas import Block, ComposeRequest, Draft
from mailblocks.segment import segment


class Predictor:
    def __init__(self, model_path: Path):
        # Load only the artifact produced by our training command, never uploaded pickles.
        self.pipeline = joblib.load(model_path)
        self.sha256 = hashlib.sha256(model_path.read_bytes()).hexdigest()
        metadata_path = model_path.with_suffix(".json")
        self.metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if self.metadata["artifact_sha256"] != self.sha256:
            raise ValueError("Хеш модели не совпадает с метаданными; повторите обучение")

    def compose(self, request: ComposeRequest) -> dict:
        paragraphs = segment(request.source)
        if len(paragraphs) > 100:
            raise ValueError("Допускается не больше 100 абзацев")
        probabilities = self.pipeline.predict_proba(paragraphs)
        classes = self.pipeline.classes_
        blocks = [
            Block(
                type=str(classes[row.argmax()]),
                text=text,
                confidence=round(float(row.max()), 4),
                source_index=i,
            )
            for i, (text, row) in enumerate(zip(paragraphs, probabilities))
        ]
        headings = [b.text.lstrip("# ") for b in blocks if b.type == "heading"]
        intros = [b.text for b in blocks if b.type == "intro"]
        draft = Draft(
            subject=(headings[0] if headings else "Черновик рассылки")[:200],
            preheader=(intros[0] if intros else "")[:140],
            brand=request.brand,
            theme=request.theme,
            blocks=blocks,
        )
        warnings = []
        if self.metadata.get("data_kind") == "synthetic":
            warnings.append("Модель обучена на синтетическом учебном корпусе. Проверьте все блоки.")
        if any(b.confidence < 0.60 for b in blocks):
            warnings.append("Есть блоки с оценкой ниже 0,60: проверьте их типы вручную.")
        if not headings:
            warnings.append("Заголовок не найден — укажите тему письма вручную.")
        warnings.append("Ссылка отписки не задана; добавьте её перед использованием письма.")
        return {"draft": draft.model_dump(), "warnings": warnings, "model_sha256": self.sha256}
