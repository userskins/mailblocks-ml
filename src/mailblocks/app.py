import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from mailblocks.predict import Predictor
from mailblocks.render import render_email
from mailblocks.schemas import LABEL_NAMES, ComposeRequest, Draft

PACKAGE = Path(__file__).parent


def create_app(model_path: Path | None = None) -> FastAPI:
    model_path = model_path or Path(
        os.environ.get("MAILBLOCKS_MODEL", "models/block_classifier.joblib")
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.predictor = Predictor(model_path) if model_path.exists() else None
        yield

    app = FastAPI(title="MailBlocks ML", version="0.1.0", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=PACKAGE / "static"), name="static")
    templates = Jinja2Templates(directory=PACKAGE / "templates")

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        return templates.TemplateResponse(
            request=request, name="index.html", context={"labels": LABEL_NAMES}
        )

    @app.get("/health")
    def health():
        predictor = app.state.predictor
        return {
            "status": "ok" if predictor else "model_missing",
            "model_loaded": bool(predictor),
            "model_sha256": predictor.sha256 if predictor else None,
            "data_kind": predictor.metadata["data_kind"] if predictor else None,
        }

    @app.post("/api/compose")
    def compose(payload: ComposeRequest):
        if app.state.predictor is None:
            raise HTTPException(503, "Модель отсутствует. Выполните python -m mailblocks.train")
        try:
            return app.state.predictor.compose(payload)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/render")
    def render(payload: Draft):
        result = render_email(payload)
        result["warnings"] = (
            []
            if payload.unsubscribe_url
            else ["Добавьте ссылку отписки перед использованием письма."]
        )
        return result

    return app


app = create_app()
