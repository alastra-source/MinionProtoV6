# -*- coding: utf-8 -*-
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


def normalize_name(s: str) -> str:
    return "".join(ch for ch in (s or "").lower().strip() if ch.isalnum())


@dataclass
class Dependency:
    name: str
    min_version: Optional[int] = None


@dataclass
class Manifest:
    path: Path
    title: str = ""
    version: str = ""
    addon_version: Optional[int] = None
    api_version: List[int] = field(default_factory=list)
    depends_on: List[Dependency] = field(default_factory=list)
    optional_depends_on: List[Dependency] = field(default_factory=list)
    is_library: bool = False
    encoding: str = "utf-8"
    has_bom: bool = False
    long_lines: List[int] = field(default_factory=list)
    issues: List[str] = field(default_factory=list)

    @property
    def addon_name(self) -> str:
        return self.path.parent.name if self.path and self.path.parent else ""

    @property
    def stem(self) -> str:
        return self.path.stem if self.path else ""


@dataclass
class CatalogItem:
    id: int
    title: str
    version: str
    author: str = ""
    category: str = ""
    category_id: int = 0
    description: str = ""
    download_uri: str = ""
    is_library: bool = False
    last_update: int | str = 0
    api_version: List[int] = field(default_factory=list)
    thumbnail: str = ""


@dataclass
class ScannedAddon:
    manifest: Manifest
    standalone: bool = True
    embedded_in: str = ""
    depth: int = 0
    fingerprint: str = ""


@dataclass
class StatusInfo:
    catalog_item: Optional[CatalogItem]
    scanned: Optional[ScannedAddon]
    status: str = "not_installed"
    local_modified: bool = False


def manifest_keys(m: Manifest):
    keys = set()
    for val in (m.title, m.addon_name, m.stem):
        k = normalize_name(val)
        if k:
            keys.add(k)
    return keys
