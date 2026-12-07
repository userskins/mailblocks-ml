import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from mailblocks.app import create_app
from mailblocks.predict import Predictor
from mailblocks.render import render_email
from mailblocks.schemas import Block, ComposeRequest, Draft
from mailblocks.segment import segment
from mailblocks.train import load_data, split_data


def test_group_splits_and_no_test_selection(model_bundle):
    _, report = model_bundle
    development, test = (set(report["splits"][key]["groups"]) for key in ("development", "test"))
    assert not development & test
    validation_ids = []
    for fold in report["protocol"]["folds"]:
        train, val = set(fold["train_groups"]), set(fold["validation_groups"])
        assert not train & val and not (train | val) & test
        assert train | val == development
        validation_ids.extend(fold["validation_ids"])
    assert sorted(validation_ids) == sorted(report["splits"]["development"]["ids"])
    assert report["data_kind"] == "synthetic"
    best = max(report["experiments"], key=lambda k: report["experiments"][k]["cv_macro_f1_mean"])
    assert report["selected_model"] == best
    assert report["test"]["macro_f1"] >= 0
    assert all("test" not in result for result in report["experiments"].values())
    assert len(report["experiments"]) == 6
    assert all(len(e["folds"]) == 3 for e in report["experiments"].values())
    assert len(report["test_predictions"]) == report["splits"]["test"]["rows"]


def test_composition_preserves_every_paragraph_and_order(model_bundle):
    model, _ = model_bundle
    source = "Точный заголовок\n\n15 декабря, 18:00 МСК. Цена 700 ₽.\n\nЗапись: https://example.org/a?x=1&y=2"
    response = Predictor(model).compose(ComposeRequest(source=source))
    draft = Draft.model_validate(response["draft"])
    content = [b for b in draft.blocks if b.source_index is not None]
    assert [b.text for b in content] == segment(source)
    assert [b.source_index for b in content] == [0, 1, 2]
    rendered = render_email(draft)
    assert "700 ₽" in rendered["html"] and "18:00 МСК" in rendered["text"]
    assert 'href="https://example.org/a?x=1&amp;y=2"' in rendered["html"]


def test_html_and_subject_are_escaped():
    draft = Draft(
        subject="<script>alert(1)</script>",
        brand="<img src=x onerror=alert(1)>",
        blocks=[
            Block(type="details", text="<script>alert(2)</script>\njavascript:alert(3)"),
            Block(type="list", text="- <img src=x onerror=alert(4)>\n- https://example.org"),
        ],
    )
    rendered = render_email(draft)["html"]
    assert "<script>" not in rendered and "<img " not in rendered
    assert "&lt;script&gt;" in rendered
    assert 'href="javascript:' not in rendered
    assert "<ul" in rendered


def test_unsubscribe_scheme_validation():
    with pytest.raises(ValidationError):
        Draft(
            unsubscribe_url="javascript:alert(1)", blocks=[Block(type="footer", text="До встречи")]
        )


def test_api_compose_edit_render_and_health(model_bundle):
    model, report = model_bundle
    with TestClient(create_app(model)) as client:
        assert client.get("/").status_code == 200
        assert client.get("/static/app.js").status_code == 200
        assert client.get("/health").json()["model_sha256"] == report["artifact_sha256"]
        response = client.post(
            "/api/compose", json={"source": "Анонс\n\nЗапишитесь: https://example.org"}
        )
        assert response.status_code == 200
        draft = response.json()["draft"]
        draft["blocks"][1]["type"] = "heading"
        draft["blocks"][1]["text"] = "Изменённый заголовок"
        draft["unsubscribe_url"] = "https://example.org/unsubscribe"
        output = client.post("/api/render", json=draft)
        assert output.status_code == 200
        assert "Изменённый заголовок" in output.json()["html"]
        assert "Отписаться" in output.json()["html"]
        assert not any("Добавьте ссылку отписки" in w for w in output.json()["warnings"])
        assert client.post("/api/compose", json={"source": "   "}).status_code == 422
        assert client.post("/api/compose", json={"source": "a" * 20001}).status_code == 422
        assert (
            client.post("/api/compose", json={"source": "\n\n".join(["x"] * 101)}).status_code
            == 422
        )


def test_missing_model_has_actionable_error(tmp_path):
    with TestClient(create_app(tmp_path / "absent.joblib")) as client:
        assert client.get("/health").json()["model_loaded"] is False
        response = client.post("/api/compose", json={"source": "Текст"})
        assert response.status_code == 503
        assert "mailblocks.train" in response.json()["detail"]


def test_rejects_leaking_duplicates_and_campaigns(tmp_path):
    rows = [
        dict(
            id=str(i),
            campaign_id=str(i),
            group_id=str(i),
            text=f"Text {i}",
            label="heading",
            provenance="human",
        )
        for i in range(6)
    ]
    rows[-1]["text"] = rows[0]["text"]
    data = tmp_path / "bad.jsonl"
    data.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate text"):
        load_data(data)
    rows[-1]["text"] = "Distinct text"
    rows[-1]["campaign_id"] = rows[0]["campaign_id"]
    data.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    with pytest.raises(ValueError, match="campaign"):
        load_data(data)


def test_incomplete_class_coverage_is_rejected():
    rows = [dict(group_id=str(i), label="heading") for i in range(10)]
    with pytest.raises(ValueError, match="lacks classes"):
        split_data(rows, 42)
