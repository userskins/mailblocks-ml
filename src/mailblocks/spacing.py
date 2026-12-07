"""School spacing applies to content only; fixed catalog shells remain intact."""

import re

from bs4 import BeautifulSoup, NavigableString, Tag

from mailblocks.schemas import Block

TEXT = {"intro", "details", "list"}
CATALOG_ROLES = {
    4: "details",
    7: "details",
    9: "heading",
    10: "details",
    11: "image",
    12: "heading",
    13: "event_facts",
    14: "list",
    15: "list",
    16: "event_facts",
    17: "list",
    18: "list",
    19: "button",
    20: "button",
    21: "button",
}


def block_role(block: Block) -> str:
    if block.type != "layout":
        return "event_facts" if block.role == "event_facts" else block.type
    if block.catalog_id:
        number = int(block.catalog_id[-3:])
        if 25 <= number <= 36:
            return "fixed_footer"
        if number in {1, 2, 3, 5}:
            return "fixed_header"
        return CATALOG_ROLES.get(number, "original")
    return "original"


def desired_gap(previous: str | None, current: str) -> int:
    if previous is None:
        return 0
    if current == "social":
        return 0
    if current in {"fixed_footer", "footer"} or previous == "fixed_header":
        return 25
    if current in {"button", "cta"} or previous in {"button", "cta"}:
        return 25
    if current in {"image", "banner"} or previous in {"image", "banner"}:
        return 15
    if current == "event_facts" or current in TEXT and previous in TEXT | {"event_facts"}:
        return 10
    return 25


def _zero_edge(soup: BeautifulSoup, side: str) -> None:
    # Only edge cells on a path to actual content. Inner row spacing is retained.
    visible = [
        node
        for node in soup.descendants
        if (
            isinstance(node, NavigableString)
            and node.strip()
            or isinstance(node, Tag)
            and node.name == "img"
        )
    ]
    if not visible:
        return
    node = visible[0 if side == "top" else -1]
    for parent in node.parents:
        if not isinstance(parent, Tag) or parent.name != "td":
            continue
        style = parent.get("style", "")
        # A ruled heading's padding is inside its border, not inter-block space.
        if re.search(r"border(?:-(?:top|bottom))?(?:-width|-style)?\s*:", style):
            continue
        parent["style"] = style.rstrip(";") + f";padding-{side}:0px"
        parent["class"] = [
            c for c in parent.get("class", []) if not c.startswith(f"em-mob-padding_{side}-")
        ]
        parent["class"].append(f"em-mob-padding_{side}-0")


def normalize_content_layout(value: str, top: int, bottom: int) -> str:
    soup = BeautifulSoup(value, "html.parser")
    for side in ("top", "bottom"):
        _zero_edge(soup, side)
    cell = soup.find("td")
    if cell:
        cell["style"] = cell.get("style", "").rstrip(";") + (
            f";padding-top:{top}px;padding-bottom:{bottom}px"
        )
        classes = [
            c for c in cell.get("class", []) if not re.match(r"em-mob-padding_(?:top|bottom)-", c)
        ]
        cell["class"] = classes + [f"em-mob-padding_top-{top}", f"em-mob-padding_bottom-{bottom}"]
    return str(soup)


def plan_spacing(blocks: list[Block]) -> list[dict]:
    plans, previous, previous_bottom = [], None, 0
    for index, block in enumerate(blocks):
        role = block_role(block)
        controlled = block.spacing_mode == "school" and role not in {
            "original",
            "fixed_header",
            "fixed_footer",
            "spacer",
            "social",
            "footer",
        }
        target = block.gap_before_px
        if target is None:
            target = desired_gap(previous, role)
        top, bottom, wrapper_top = block.style.padding_top, block.style.padding_bottom, 0
        if controlled:
            if previous_bottom > target and plans and plans[-1]["controlled"]:
                # Move the boundary interval to this block; never add two full gaps.
                plans[-1]["bottom"] = 0
                previous_bottom = 0
            top = max(0, target - previous_bottom)
            bottom = 25 if role in {"button", "cta"} else 0
        elif role in {"fixed_footer", "footer", "social"} and block.spacing_mode == "school":
            if plans and plans[-1]["controlled"]:
                plans[-1]["bottom"] = 0
                previous_bottom = 0
            wrapper_top = max(0, target - previous_bottom)
        audit = {
            "block": index + 1,
            "role": role,
            "controlled": controlled,
            "requested_gap_px": target if controlled else None,
            "top": top,
            "bottom": bottom,
            "wrapper_top": wrapper_top,
            "mode": "school" if controlled else "original",
        }
        plans.append(audit)
        previous = role
        previous_bottom = bottom if controlled else 0
    return plans
