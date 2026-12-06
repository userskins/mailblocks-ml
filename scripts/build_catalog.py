"""Build distributable layout samples without the source's contact details and copy."""

import argparse
import json
from pathlib import Path

from mailblocks.catalog import extract_catalog

parser = argparse.ArgumentParser()
parser.add_argument("source", type=Path)
parser.add_argument(
    "--output", type=Path, default=Path("src/mailblocks/catalog/design-school.json")
)
args = parser.parse_args()
entries = extract_catalog(args.source.read_text(encoding="utf-8-sig"), anonymize=True)
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(
    json.dumps(
        {
            "schema_version": 1,
            "school": "Школа дизайна НИУ ВШЭ",
            "sample_copy": True,
            "entries": entries,
        },
        ensure_ascii=False,
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
print(f"Prepared {len(entries)} distributable block layouts")
