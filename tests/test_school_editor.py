import base64
import io
import json
import zipfile
from email import policy
from email.parser import BytesParser
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from mailblocks.app import create_app
from mailblocks.catalog import extract_catalog
from mailblocks.exports import export_eml, export_zip
from mailblocks.importer import import_email
from mailblocks.predict import Predictor
from mailblocks.render import draft_warnings, render_email
from mailblocks.schemas import Block, ComposeRequest, Draft, ImportRequest


@pytest.fixture
def uploaded_image():
    image = Image.new("RGB", (16, 8), "white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def test_school_is_fixed_and_no_style_selector():
    draft = Draft(blocks=[Block(type="details", text="Пример")], theme="editorial")
    assert "theme" not in draft.model_dump()
    with TestClient(create_app(Path("missing-model.joblib"))) as client:
        page = client.get("/").text
        assert 'id="theme"' not in page and 'id="source-profile"' not in page
        assert "Рассылки Школы дизайна" in page
    assert "#f0f1f3" in render_email(draft)["html"]


def test_brief_metadata_buttons_and_missing_asset(model_bundle):
    model, _ = model_bundle
    source = (
        "Тема: Открытие выставки\nПрехедер: Приглашаем вас\n\nбаннер рассылка.png\n\n"
        "Здравствуйте! Ждём вас на выставке.\n\n"
        "(кнопка) Подробнее https://example.org/event\n"
        "(кнопка) Ваш пригласительный Город_фрагментация.png"
    )
    draft = Draft.model_validate(Predictor(model).compose(ComposeRequest(source=source))["draft"])
    assert draft.subject == "Открытие выставки" and draft.preheader == "Приглашаем вас"
    assert draft.source_text == source
    assert draft.blocks[0].type == "banner" and draft.blocks[0].asset_name == "баннер рассылка.png"
    buttons = [b for b in draft.blocks if b.type == "button"]
    assert len(buttons) == 2
    assert buttons[0].link_url == "https://example.org/event"
    assert buttons[1].button_label == "Ваш пригласительный"
    assert buttons[1].link_url is None and buttons[1].link_asset_name == "Город_фрагментация.png"
    assert any("нет ссылки" in warning for warning in draft_warnings(draft))


def test_all_38_sections_include_empty_service_blocks():
    source = (
        "<table>"
        + "".join(
            '<tr em="block"><td>Текст</td></tr>'
            if i != 22
            else '<tr em="block"><td style="height:25px">&nbsp;</td></tr>'
            for i in range(38)
        )
        + "</table>"
    )
    entries = extract_catalog(source)
    assert len(entries) == 38
    assert [e["id"] for e in entries] == [f"shd-{i:03d}" for i in range(1, 39)]
    assert entries[22]["block"]["layout_html"]
    assert len({e["id"] for e in entries}) == 38


def test_distributable_catalog_has_no_original_contact_links():
    path = Path(__file__).parents[1] / "src/mailblocks/catalog/design-school.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["sample_copy"] is True and len(data["entries"]) == 38
    for entry in data["entries"]:
        block = Block.model_validate(entry["block"])
        assert block.catalog_id == entry["id"]
        assert all(
            not a.get("href") for a in BeautifulSoup(block.layout_html, "html.parser").find_all("a")
        )


def test_import_preserves_rich_content_and_resolves_unsubscribe():
    source = """<html><title>Пример</title><body><table>
    <tr em="block"><td><div style="font-size:36px">Заголовок</div></td></tr>
    <tr em="block"><td><b>Важно</b><a href="https://example.org/event">Подробнее</a>
    <img src="https://example.org/banner.png" width="550" onerror="alert(1)"></td></tr>
    <tr em="block"><td bgcolor="#000001"><div style="color:#fffffe">Подвал</div>
    <a href="{{UnsubscribeUrl}}">Отказаться от рассылки</a></td></tr></table></body></html>"""
    draft = Draft.model_validate(import_email(ImportRequest(html=source))["draft"])
    draft.unsubscribe_url = "https://example.org/unsubscribe"
    rendered = render_email(draft)["html"]
    assert len(draft.blocks) == 3
    assert "<b>Важно</b>" in rendered and 'width="550"' in rendered
    assert "onerror" not in rendered
    assert 'href="https://example.org/unsubscribe"' in rendered
    assert "{{UnsubscribeUrl}}" not in rendered


def test_native_button_highlights_and_image_export(uploaded_image):
    draft = Draft(
        subject="Проверка",
        blocks=[
            Block(type="banner", image_url=uploaded_image, image_alt="Баннер"),
            Block(
                type="details",
                text="Важный текст",
                rich_html='<strong>Важный</strong> <span style="color:#1c52dc">текст</span>',
            ),
            Block(
                type="button",
                text="Регистрация",
                button_label="Регистрация",
                link_url="https://example.org/register",
            ),
        ],
    )
    rendered = render_email(draft)
    assert "<strong>Важный</strong>" in rendered["html"]
    assert 'href="https://example.org/register"' in rendered["html"]
    assert "background:#000000" in rendered["html"]
    bundle = zipfile.ZipFile(io.BytesIO(export_zip(draft, rendered)))
    assets = [n for n in bundle.namelist() if n.startswith("images/")]
    assert len(assets) == 1 and "data:image" not in bundle.read("newsletter.html").decode()
    assert assets[0] in bundle.read("newsletter.html").decode()
    message = BytesParser(policy=policy.default).parsebytes(export_eml(draft, rendered))
    assert len([p for p in message.walk() if p.get_content_maintype() == "image"]) == 1
    assert "cid:image-" in message.get_body(preferencelist=("html",)).get_content()
    assert any("ZIP" in warning for warning in draft_warnings(draft))


def test_unsafe_html_urls_and_fake_image_rejected():
    block = Block(
        type="layout",
        layout_html="""<table><tr><td><script>alert(1)</script>
        <a href="javascript:alert(2)">Ссылка</a><img src="x" onerror="alert(3)">
        <span style="position:fixed;background-image:url(https://example.org/x)">Текст</span>
        </td></tr></table>""",
    )
    assert "<script" not in block.layout_html and "onerror" not in block.layout_html
    assert "javascript:" not in block.layout_html and "position:" not in block.layout_html
    assert "background-image" not in block.layout_html
    with pytest.raises(ValidationError):
        Block(type="image", image_url="data:image/png;base64,bm90LWFuLWltYWdl")
    with pytest.raises(ValidationError):
        Block(type="button", text="Кнопка", link_url="javascript:alert(1)")


def test_catalog_api_and_binary_exports(uploaded_image, tmp_path, monkeypatch):
    monkeypatch.setenv("MAILBLOCKS_CATALOG_PATH", str(tmp_path / "absent.html"))
    with TestClient(create_app(tmp_path / "missing.joblib")) as client:
        catalog = client.get("/api/catalog").json()
        assert catalog["count"] == 38 and catalog["source"] == "sample"
        draft = Draft(blocks=[Block(type="image", image_url=uploaded_image)]).model_dump()
        for kind, content_type in [("zip", "application/zip"), ("eml", "message/rfc822")]:
            response = client.post("/api/export/" + kind, json=draft)
            assert response.status_code == 200 and content_type in response.headers["content-type"]
        assert client.post("/api/import-draft", json=draft).status_code == 200
