from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator, model_validator

from mailblocks.media import image_url, safe_link
from mailblocks.richtext import sanitize_html, text_content

Label = Literal["heading", "intro", "details", "list", "cta", "footer"]
LABELS = ("heading", "intro", "details", "list", "cta", "footer")
LABEL_NAMES = {
    "heading": "Заголовок",
    "intro": "Вступление",
    "details": "Текст",
    "list": "Список",
    "cta": "Призыв к действию",
    "footer": "Подвал",
}
BlockType = Literal[
    "heading",
    "intro",
    "details",
    "list",
    "cta",
    "footer",
    "banner",
    "image",
    "button",
    "divider",
    "spacer",
    "social",
    "layout",
]
BLOCK_NAMES = {
    **LABEL_NAMES,
    "banner": "Баннер / шапка",
    "image": "Изображение",
    "button": "Кнопка",
    "divider": "Разделитель",
    "spacer": "Отступ",
    "social": "Соцсети",
    "layout": "Составной блок",
}
Color = str


class BlockStyle(BaseModel):
    background: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    font_size: int | None = Field(default=None, ge=8, le=72)
    align: Literal["left", "center", "right"] = "left"
    padding_top: int = Field(default=15, ge=0, le=100)
    padding_bottom: int = Field(default=15, ge=0, le=100)
    padding_x: int = Field(default=25, ge=0, le=100)
    heading_level: Literal["title", "section"] = "section"
    button_background: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    button_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    button_width: int = Field(default=268, ge=80, le=700)
    button_radius: int = Field(default=0, ge=0, le=40)


class SocialLink(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    url: str = Field(max_length=4000)
    image_url: str | None = Field(default=None, max_length=4300000)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value):
        return safe_link(value)

    @field_validator("image_url")
    @classmethod
    def validate_image(cls, value):
        return image_url(value) if value else None


class Block(BaseModel):
    type: BlockType
    role: Literal["content", "event_facts", "digest_heading", "reminder_heading"] = "content"
    spacing_mode: Literal["school", "original"] = "school"
    gap_before_px: Literal[0, 10, 15, 25, 35] | None = None
    text: str = Field(default="", max_length=20000)
    rich_html: str | None = Field(default=None, max_length=80000)
    layout_html: str | None = Field(default=None, max_length=6000000)
    name: str = Field(default="", max_length=180)
    catalog_id: str | None = Field(default=None, pattern=r"^shd-\d{3}$")
    image_url: str | None = Field(default=None, max_length=4300000)
    image_alt: str = Field(default="", max_length=500)
    image_width: int = Field(default=550, ge=32, le=800)
    background_image_url: str | None = Field(default=None, max_length=4000)
    link_url: str | None = Field(default=None, max_length=4000)
    button_label: str = Field(default="", max_length=300)
    asset_name: str = Field(default="", max_length=500)
    link_asset_name: str = Field(default="", max_length=500)
    height: int = Field(default=25, ge=0, le=150)
    social_links: list[SocialLink] = Field(default_factory=list, max_length=12)
    style: BlockStyle = Field(default_factory=BlockStyle)
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_index: int | None = Field(default=None, ge=0)

    @field_validator("image_url")
    @classmethod
    def validate_image(cls, value):
        return image_url(value) if value else None

    @field_validator("background_image_url")
    @classmethod
    def validate_background(cls, value):
        return safe_link(value, image=True) if value else None

    @field_validator("link_url")
    @classmethod
    def validate_link(cls, value):
        return safe_link(value) if value else None

    @field_validator("rich_html", "layout_html")
    @classmethod
    def clean_html(cls, value):
        return sanitize_html(value) if value else None

    @model_validator(mode="after")
    def validate_content(self):
        if self.type in {"heading", "intro", "details", "list", "cta", "footer", "button"}:
            if (
                not self.text.strip()
                and not text_content(self.rich_html or "").strip()
                and not self.button_label.strip()
            ):
                raise ValueError("Добавьте текст блока")
        if self.type == "layout" and not self.layout_html:
            raise ValueError("Составной блок должен содержать HTML")
        return self


class Draft(BaseModel):
    subject: str = Field(default="Черновик рассылки", min_length=1, max_length=200)
    preheader: str = Field(default="", max_length=300)
    brand: str = Field(default="Школа дизайна НИУ ВШЭ", min_length=1, max_length=100)
    unsubscribe_url: str | None = None
    source_text: str = Field(default="", max_length=20000)
    blocks: list[Block] = Field(min_length=1, max_length=150)

    @field_validator("unsubscribe_url")
    @classmethod
    def safe_url(cls, value):
        if value is not None:
            parts = urlsplit(value)
            if parts.scheme not in {"http", "https"} or not parts.netloc:
                raise ValueError("Нужен абсолютный http(s)-адрес отписки")
            return safe_link(value)
        return value

    @model_validator(mode="after")
    def size_limit(self):
        if sum(len(b.model_dump_json()) for b in self.blocks) > 16000000:
            raise ValueError("Письмо слишком большое; уменьшите объём изображений")
        return self


class ComposeRequest(BaseModel):
    source: str = Field(min_length=1, max_length=20000)
    brand: str = Field(default="Школа дизайна НИУ ВШЭ", min_length=1, max_length=100)

    @field_validator("source")
    @classmethod
    def nonempty(cls, value):
        if not value.strip():
            raise ValueError("Добавьте исходный текст")
        return value


class ImportRequest(BaseModel):
    html: str = Field(min_length=1, max_length=1500000)
