"""Shared locations and validation for the offline Docker build."""

import json
from pathlib import Path

book = Path("/book")
out = Path("/out")
print_data = Path("/tmp/print.json")


def load(name):
    return json.loads((book / name).read_text(encoding="utf-8"))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def edition_path(extension):
    name = load("structure.json")["filename"]
    check(name and Path(name).name == name, "Invalid edition filename")
    return out / f"{name}.{extension}"
