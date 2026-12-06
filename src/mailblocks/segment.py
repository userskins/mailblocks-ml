import re


def segment(source: str) -> list[str]:
    """Split on blank lines; never discard content or change paragraph order."""
    return [
        part.strip() for part in re.split(r"\n\s*\n", source.replace("\r\n", "\n")) if part.strip()
    ]
