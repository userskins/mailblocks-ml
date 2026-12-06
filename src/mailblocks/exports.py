import hashlib
import io
import zipfile
from email.message import EmailMessage

from bs4 import BeautifulSoup

from mailblocks.media import decode_image
from mailblocks.schemas import Draft


def packaged_images(html: str, cid: bool = False) -> tuple[str, dict]:
    soup = BeautifulSoup(html, "html.parser")
    assets = {}
    for image in soup.find_all("img"):
        source = image.get("src", "")
        if source.startswith("data:"):
            raw, mime, extension = decode_image(source)
            key = hashlib.sha256(raw).hexdigest()[:20]
            name = f"image-{key}.{extension}"
            assets[name] = (raw, mime)
            image["src"] = f"cid:{name}@mailblocks" if cid else f"images/{name}"
    return str(soup), assets


def export_zip(draft: Draft, rendered: dict) -> bytes:
    html, assets = packaged_images(rendered["html"])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("newsletter.html", html)
        bundle.writestr("newsletter.txt", rendered["text"])
        bundle.writestr("draft.json", draft.model_dump_json(indent=2))
        for name, (raw, _) in assets.items():
            bundle.writestr("images/" + name, raw)
    return buffer.getvalue()


def export_eml(draft: Draft, rendered: dict) -> bytes:
    html, assets = packaged_images(rendered["html"], cid=True)
    message = EmailMessage()
    message["Subject"] = draft.subject
    message["X-Unsent"] = "1"
    message.set_content(rendered["text"])
    message.add_alternative(html, subtype="html")
    related = message.get_payload()[-1]
    for name, (raw, mime) in assets.items():
        related.add_related(
            raw,
            maintype="image",
            subtype=mime.split("/")[1],
            cid=f"<{name}@mailblocks>",
            filename=name,
            disposition="inline",
        )
    return message.as_bytes()
