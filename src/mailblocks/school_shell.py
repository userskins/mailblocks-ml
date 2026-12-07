"""Default School of Design shell uses the supplied catalog, with no ML inference."""

from mailblocks.catalog import load_catalog
from mailblocks.schemas import Block, Draft

DEFAULT_HEADER = "shd-005"
DEFAULT_FOOTER = "shd-034"
HEADERS = {"shd-001", "shd-002", "shd-003", DEFAULT_HEADER}
FOOTERS = {f"shd-{i:03d}" for i in range(25, 37)}


def with_school_shell(blocks: list[Block]) -> tuple[list[Block], list[str]]:
    entries, source = load_catalog()
    by_id = {entry["id"]: entry["block"] for entry in entries}
    result, inserted = list(blocks), False
    if not any(b.type == "banner" or b.catalog_id in HEADERS for b in result):
        result.insert(0, Block.model_validate(by_id[DEFAULT_HEADER]))
        inserted = True
    if not any(b.catalog_id in FOOTERS for b in result):
        result.append(Block.model_validate(by_id[DEFAULT_FOOTER]))
        inserted = True
    warnings = []
    if inserted and source == "sample":
        warnings.append(
            "Стандартные шапка и подвал взяты из обезличенного каталога. "
            "Заполните контакты и ссылки или подключите свой оригинал каталога."
        )
    return result, warnings


def new_school_draft() -> dict:
    blocks, warnings = with_school_shell(
        [
            Block(
                type="details",
                text="Привет, это Школа дизайна НИУ ВШЭ!",
                rich_html="<strong>Привет, это Школа дизайна НИУ ВШЭ!</strong>",
            ),
        ]
    )
    return {
        "draft": Draft(subject="Новая рассылка", blocks=blocks).model_dump(),
        "warnings": warnings,
        "model_sha256": None,
    }
