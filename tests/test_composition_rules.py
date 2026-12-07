from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from mailblocks.app import create_app
from mailblocks.brief import parse_brief
from mailblocks.render import render_email
from mailblocks.schemas import Block, Draft
from mailblocks.school_shell import (
    DEFAULT_FOOTER,
    DEFAULT_HEADER,
    new_school_draft,
    with_school_shell,
)
from mailblocks.spacing import normalize_content_layout, plan_spacing


def test_native_boundary_intervals_do_not_add_two_paddings():
    blocks = [
        Block(type="banner"),
        Block(type="details", text="Первый"),
        Block(type="details", text="Второй"),
        Block(type="list", role="event_facts", text="Когда: завтра"),
        Block(type="button", text="Записаться"),
        Block(type="details", text="Следующий сюжет", gap_before_px=35),
        Block(type="image"),
        Block(type="details", text="Подпись"),
    ]
    plan = plan_spacing(blocks)
    assert [p["top"] for p in plan] == [0, 15, 10, 10, 25, 10, 15, 15]
    assert plan[4]["bottom"] + plan[5]["top"] == 35
    blocks[5].gap_before_px = 10
    plan = plan_spacing(blocks)
    assert plan[4]["bottom"] + plan[5]["top"] == 10
    draft = Draft(blocks=blocks)
    rendered = BeautifulSoup(render_email(draft)["html"], "html.parser")
    assert "padding:10px 25px 0px" in rendered.select_one('[data-mb-block="3"]')["style"]


def test_standard_header_then_content_and_fixed_footer():
    header = Block(
        type="layout",
        catalog_id="shd-005",
        layout_html='<table><tr><td style="padding:35px 25px 45px">Шапка</td></tr></table>',
    )
    footer = Block(
        type="layout",
        catalog_id="shd-025",
        layout_html='<table><tr><td style="padding:30px 25px">Подвал</td></tr></table>',
    )
    blocks = [header, Block(type="details", text="Текст"), Block(type="button", text="CTA"), footer]
    plan = plan_spacing(blocks)
    assert plan[1]["top"] == 25
    assert plan[2]["bottom"] == 0 and plan[3]["wrapper_top"] == 25
    output = render_email(Draft(blocks=blocks))["html"]
    assert 'style="padding:35px 25px 45px"' in output
    assert 'style="padding:30px 25px"' in output


def test_catalog_normalization_preserves_structure_horizontal_padding_and_links():
    source = '<table><tr><td class="em-mob-padding_top-25" style="padding:25px"><table><tr><td style="padding-bottom:10px">A</td></tr><tr><td style="padding-bottom:10px"><a href="https://example.org/exact?x=1&amp;y=2"><b>B</b></a></td></tr></table></td></tr></table>'
    result = normalize_content_layout(source, 10, 0)
    soup = BeautifulSoup(result, "html.parser")
    assert len(soup.find_all("table")) == 2 and len(soup.find_all("tr")) == 3
    assert soup.find("td")["style"].startswith("padding:25px;")
    assert "em-mob-padding_top-10" in soup.find("td")["class"]
    assert "em-mob-padding_top-25" not in soup.find("td")["class"]
    assert soup.find("a")["href"] == "https://example.org/exact?x=1&y=2"
    assert soup.find("b").text == "B"
    assert soup.find_all("td")[1]["style"].startswith("padding-bottom:10px;")
    assert "padding-bottom:0px" not in soup.find_all("td")[1]["style"]


def test_imported_layout_is_never_rewritten_by_default():
    source = '<table><tr><td style="padding:37px 19px">Original</td></tr></table>'
    block = Block(type="layout", layout_html=source, spacing_mode="original")
    output = BeautifulSoup(render_email(Draft(blocks=[block]))["html"], "html.parser")
    original_cell = output.find(string="Original").parent
    assert original_cell["style"] == "padding:37px 19px"


def test_event_facts_two_distinct_buttons_and_missing_link_survive():
    metadata, items = parse_brief(
        "Тема: Встреча\nПрехедер: Школа\u00a0дизайна\nЦА: служебные данные\nТекст:\n\n"
        "Когда: 18 декабря, 19:00\nГде: Малая Пионерская, 12\n\nУчастие: по приглашению\n\n"
        "Кнопка: О выставке https://example.org/exhibition?x=1&y=2\n"
        "(кнопка) О курсе https://example.org/course\n\nЗарегистрироваться"
    )
    assert metadata == {"subject": "Встреча", "preheader": "Школа дизайна"}
    blocks = [item["block"] for item in items]
    assert len(blocks) == 4
    facts = blocks[0]
    assert facts.role == "event_facts"
    soup = BeautifulSoup(facts.rich_html, "html.parser")
    assert len(soup.find_all("li")) == 3 and "list-style-type:square" in facts.rich_html
    assert [b.text for b in soup.find_all("strong")] == ["Когда:", "Где:", "Участие:"]
    assert blocks[1].link_url == "https://example.org/exhibition?x=1&y=2"
    assert blocks[1].style.button_background == "#ffffff"
    assert blocks[2].link_url == "https://example.org/course"
    assert blocks[3].link_url is None and blocks[3].button_label == "ЗАРЕГИСТРИРОВАТЬСЯ"
    output = render_email(Draft(blocks=blocks))["html"]
    assert 'aria-disabled="true"' in output and 'href="#"' not in output
    assert "служебные данные" not in output


def test_registration_prose_is_not_mistaken_for_button():
    _, items = parse_brief("Регистрация на курс открыта до пятницы.")
    assert items == [{"text": "Регистрация на курс открыта до пятницы.", "source_index": 0}]


def test_default_shell_is_present_once_and_custom_header_is_respected():
    draft = Draft.model_validate(new_school_draft()["draft"])
    assert draft.blocks[0].catalog_id == DEFAULT_HEADER
    assert draft.blocks[-1].catalog_id == DEFAULT_FOOTER
    twice, _ = with_school_shell(draft.blocks)
    assert [b.catalog_id for b in twice].count(DEFAULT_HEADER) == 1
    assert [b.catalog_id for b in twice].count(DEFAULT_FOOTER) == 1
    custom, _ = with_school_shell([Block(type="banner", asset_name="Мой баннер.png")])
    assert custom[0].asset_name == "Мой баннер.png"
    assert not any(b.catalog_id == DEFAULT_HEADER for b in custom)
    assert custom[-1].catalog_id == DEFAULT_FOOTER


def test_new_draft_shell_works_without_a_trained_model(tmp_path):
    with TestClient(create_app(tmp_path / "absent.joblib")) as client:
        response = client.post("/api/new-draft")
        assert response.status_code == 200
        blocks = response.json()["draft"]["blocks"]
        assert blocks[0]["catalog_id"] == DEFAULT_HEADER
        assert blocks[-1]["catalog_id"] == DEFAULT_FOOTER
