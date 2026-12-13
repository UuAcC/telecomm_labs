from __future__ import annotations

import json
from pathlib import Path

from .models import NetworkModel


def save_project(model: NetworkModel, path: str | Path) -> None:
    target = Path(path)
    target.write_text(json.dumps(model.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def load_project(path: str | Path) -> NetworkModel:
    source = Path(path)
    data = json.loads(source.read_text(encoding="utf-8"))
    return NetworkModel.from_dict(data)
