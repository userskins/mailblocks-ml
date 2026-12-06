import base64
import io
import re
from urllib.parse import urlsplit

from PIL import Image

MAX_IMAGE_BYTES = 3 * 1024 * 1024
IMAGE_TYPES = {
    "PNG": ("image/png", "png"),
    "JPEG": ("image/jpeg", "jpg"),
    "GIF": ("image/gif", "gif"),
    "WEBP": ("image/webp", "webp"),
}


def safe_link(value: str, *, image: bool = False) -> str:
    value = value.strip()
    if re.search(r"[\x00-\x20<>\"'\\()]", value):
        raise ValueError("В адресе есть недопустимые символы; используйте URL-кодирование")
    parsed = urlsplit(value)
    schemes = {"http", "https"} if image else {"http", "https", "mailto", "tel"}
    if parsed.scheme not in schemes or (parsed.scheme in {"http", "https"} and not parsed.netloc):
        raise ValueError(
            "Нужен абсолютный http(s)-адрес" if image else "Нужен http(s), mailto или tel адрес"
        )
    if parsed.username or parsed.password:
        raise ValueError("Адрес не должен содержать логин и пароль")
    return value


def decode_image(value: str) -> tuple[bytes, str, str]:
    match = re.fullmatch(r"data:(image/(?:png|jpeg|gif|webp));base64,([A-Za-z0-9+/=]+)", value)
    if not match or len(value) > MAX_IMAGE_BYTES * 4 // 3 + 100:
        raise ValueError("Изображение: PNG, JPEG, GIF или WebP, не больше 3 МБ")
    try:
        data = base64.b64decode(match[2], validate=True)
        if len(data) > MAX_IMAGE_BYTES:
            raise ValueError("Изображение больше 3 МБ")
        with Image.open(io.BytesIO(data)) as picture:
            mime, extension = IMAGE_TYPES[picture.format]
            if max(picture.size) > 12000 or picture.width * picture.height > 24000000:
                raise ValueError("Слишком большое разрешение изображения")
            picture.verify()
        if mime != match[1]:
            raise ValueError("Тип файла не совпадает с содержимым")
    except (OSError, KeyError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError("Не удалось прочитать изображение; проверьте формат и размер") from exc
    return data, mime, extension


def image_url(value: str) -> str:
    if value.startswith("data:"):
        decode_image(value)
        return value
    return safe_link(value, image=True)
