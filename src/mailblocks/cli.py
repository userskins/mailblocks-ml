import argparse
import json
from pathlib import Path

from mailblocks.predict import Predictor
from mailblocks.render import render_email
from mailblocks.schemas import ComposeRequest


def main():
    parser = argparse.ArgumentParser(description="Compose an email from a UTF-8 text file")
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=Path("outputs/demo"))
    parser.add_argument("--model", type=Path, default=Path("models/block_classifier.joblib"))
    parser.add_argument("--theme", choices=["university", "editorial"], default="university")
    args = parser.parse_args()
    request = ComposeRequest(source=args.source.read_text(encoding="utf-8-sig"), theme=args.theme)
    response = Predictor(args.model).compose(request)
    from mailblocks.schemas import Draft

    rendered = render_email(Draft.model_validate(response["draft"]))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "draft.json").write_text(
        json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.output / "email.html").write_text(rendered["html"], encoding="utf-8")
    (args.output / "email.txt").write_text(rendered["text"], encoding="utf-8")
    print(f"Saved draft.json, email.html, email.txt to {args.output}")
    for warning in response["warnings"]:
        print(f"Review: {warning}")
