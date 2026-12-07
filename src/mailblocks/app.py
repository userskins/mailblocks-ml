import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from mailblocks.catalog import load_catalog
from mailblocks.exports import export_eml, export_zip
from mailblocks.importer import import_email
from mailblocks.predict import Predictor
from mailblocks.render import draft_warnings, render_email
from mailblocks.schemas import BLOCK_NAMES, ComposeRequest, Draft, ImportRequest
from mailblocks.school_shell import new_school_draft
from mailblocks.spacing import plan_spacing

PACKAGE = Path(__file__).parent


def create_app(model_path: Path | None = None) -> FastAPI:
    model_path = model_path or Path(
        os.environ.get("MAILBLOCKS_MODEL", "models/block_classifier.joblib")
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.predictor = Predictor(model_path) if model_path.exists() else None
        yield

    app = FastAPI(title="MailBlocks ML · Школа дизайна", version="0.2.0", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=PACKAGE / "static"), name="static")
    templates = Jinja2Templates(directory=PACKAGE / "templates")

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        asset_version = max(
            (PACKAGE / "static" / name).stat().st_mtime_ns
            for name in ("app.css", "app.js", "block-editor.js", "purify.min.js")
        )
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={"labels": BLOCK_NAMES, "asset_version": asset_version},
        )

    @app.get("/health")
    def health():
        predictor = app.state.predictor
        return {
            "status": "ok" if predictor else "model_missing",
            "model_loaded": bool(predictor),
            "model_sha256": predictor.sha256 if predictor else None,
            "data_kind": predictor.metadata["data_kind"] if predictor else None,
            "reference_available": reference_path().is_file(),
        }

    @app.post("/api/compose")
    def compose(payload: ComposeRequest):
        if app.state.predictor is None:
            raise HTTPException(503, "Модель отсутствует. Выполните python -m mailblocks.train")
        try:
            return app.state.predictor.compose(payload)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/new-draft")
    def new_draft():
        return new_school_draft()

    @app.post("/api/render")
    def render(payload: Draft):
        result = render_email(payload)
        result["warnings"] = draft_warnings(payload)
        result["layout_audit"] = plan_spacing(payload.blocks)
        return result

    def reference_path():
        return Path(os.environ.get("MAILBLOCKS_REFERENCE_PATH", "data/private/reference.html"))

    @app.post("/api/import-html")
    def import_html(payload: ImportRequest):
        try:
            return import_email(payload)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/import-draft")
    def import_draft(payload: Draft):
        return {
            "draft": payload.model_dump(),
            "model_sha256": None,
            "warnings": ["Черновик загружен из JSON."],
        }

    @app.get("/api/catalog")
    def catalog():
        entries, source = load_catalog()
        return {
            "name": "Школа дизайна НИУ ВШЭ",
            "count": len(entries),
            "source": source,
            "entries": entries,
        }

    @app.get("/api/reference")
    def reference():
        path = reference_path()
        if not path.is_file():
            raise HTTPException(404, "Пример не подключён. Импортируйте HTML своего письма.")
        if path.stat().st_size > 1500000:
            raise HTTPException(422, "Пример слишком большой")
        return import_email(ImportRequest(html=path.read_text(encoding="utf-8-sig")))

    @app.post("/api/export/{kind}")
    def export(kind: str, payload: Draft):
        rendered = render_email(payload)
        if kind == "zip":
            content, media = export_zip(payload, rendered), "application/zip"
        elif kind == "eml":
            content, media = export_eml(payload, rendered), "message/rfc822"
        else:
            raise HTTPException(404, "Неизвестный формат экспорта")
        return Response(
            content,
            media_type=media,
            headers={"Content-Disposition": f'attachment; filename="newsletter.{kind}"'},
        )

    return app


app = create_app()
