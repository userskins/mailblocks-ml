from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

Label = Literal["heading", "intro", "details", "list", "cta", "footer"]
LABELS = ("heading", "intro", "details", "list", "cta", "footer")
LABEL_NAMES = {
    "heading": "Заголовок",
    "intro": "Вступление",
    "details": "Детали",
    "list": "Список",
    "cta": "Призыв к действию",
    "footer": "Подвал",
}


class Block(BaseModel):
    type: Label
    text: str = Field(min_length=1, max_length=20000)
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_index: int | None = Field(default=None, ge=0)

    @field_validator("text")
    @classmethod
    def nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Текст блока не должен быть пустым")
        return value


class Draft(BaseModel):
    subject: str = Field(default="Черновик рассылки", min_length=1, max_length=200)
    preheader: str = Field(default="", max_length=300)
    brand: str = Field(default="Редакция", min_length=1, max_length=100)
    theme: Literal["university", "editorial"] = "university"
    unsubscribe_url: str | None = None
    blocks: list[Block] = Field(min_length=1, max_length=100)

    @field_validator("unsubscribe_url")
    @classmethod
    def safe_url(cls, value: str | None) -> str | None:
        if value is not None:
            parts = urlsplit(value)
            if parts.scheme not in {"http", "https"} or not parts.netloc:
                raise ValueError("Нужен абсолютный http(s)-адрес отписки")
        return value


class ComposeRequest(BaseModel):
    source: str = Field(min_length=1, max_length=20000)
    brand: str = Field(default="Редакция", min_length=1, max_length=100)
    theme: Literal["university", "editorial"] = "university"

    @field_validator("source")
    @classmethod
    def nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Добавьте исходный текст")
        return value
