"""Load and validate config/dockets.yaml."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .match import compact

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "dockets.yaml"


@dataclass
class Docket:
    id: str
    commission: str
    title: str
    why: str = ""
    aliases: list[str] = field(default_factory=list)
    news: list[str] = field(default_factory=list)
    federal_register: bool = False

    @property
    def key(self) -> str:
        return compact(self.id)

    @property
    def slug(self) -> str:
        return self.key.lower()


@dataclass
class Config:
    settings: dict[str, Any]
    commissions: dict[str, dict[str, str]]
    dockets: list[Docket]

    def docket(self, docket_id: str) -> Docket | None:
        key = compact(docket_id)
        return next((d for d in self.dockets if d.key == key), None)

    def docket_url(self, docket: Docket) -> str:
        template = self.commissions.get(docket.commission, {}).get("docket_url", "")
        return template.format(compact=docket.key, id=docket.id)

    def commission_name(self, code: str) -> str:
        return self.commissions.get(code, {}).get("name", code)


def load_config(path: Path | str = DEFAULT_CONFIG) -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    dockets = [Docket(**d) for d in raw.get("dockets", [])]
    seen: set[str] = set()
    for d in dockets:
        if d.key in seen:
            raise ValueError(f"Duplicate docket in config: {d.id}")
        if d.commission not in raw.get("commissions", {}):
            raise ValueError(f"Docket {d.id} names unknown commission {d.commission}")
        seen.add(d.key)
    return Config(settings=raw.get("settings", {}), commissions=raw.get("commissions", {}), dockets=dockets)
