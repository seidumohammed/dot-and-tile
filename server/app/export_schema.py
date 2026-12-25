"""Write openapi.json, which the website's types are made from.

python -m app.export_schema
"""

import json
from pathlib import Path

from app.main import app

TARGET = Path(__file__).resolve().parent.parent / "openapi.json"


def schema_text() -> str:
    return json.dumps(app.openapi(), indent=2) + "\n"


if __name__ == "__main__":
    TARGET.write_text(schema_text(), encoding="utf-8", newline="\n")
