"""Template persistence for watermark GUI."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from watermark_core import WatermarkSettings


@dataclass
class TemplateRecord:
    """Represents a saved watermark template."""

    name: str
    settings: WatermarkSettings
    is_default: bool = False

    def serialize(self) -> dict:
        return {
            "name": self.name,
            "settings": self.settings.serialize(),
            "is_default": self.is_default,
        }

    @classmethod
    def deserialize(cls, payload: dict) -> "TemplateRecord":
        return cls(
            name=str(payload.get("name", "未命名模板")),
            settings=WatermarkSettings.deserialize(payload.get("settings", {})),
            is_default=bool(payload.get("is_default", False)),
        )

    def copy(self) -> "TemplateRecord":
        return TemplateRecord(self.name, self.settings.copy(), self.is_default)


class TemplateStore:
    """Store watermark templates and last-used settings on disk."""

    def __init__(self, storage_path: Optional[Path] = None) -> None:
        if storage_path is None:
            config_dir = Path.home() / ".photo_watermark"
            config_dir.mkdir(parents=True, exist_ok=True)
            storage_path = config_dir / "templates.json"
        self.storage_path = storage_path
        self._templates: List[TemplateRecord] = []
        self._last_settings: Optional[WatermarkSettings] = None
        self._load()

    # ------------------------------------------------------------------
    # Public API
    def list_templates(self) -> List[TemplateRecord]:
        return [record.copy() for record in self._templates]

    def get_default_template(self) -> Optional[TemplateRecord]:
        for record in self._templates:
            if record.is_default:
                return record.copy()
        return None

    def save_template(self, name: str, settings: WatermarkSettings) -> TemplateRecord:
        name = name.strip()
        if not name:
            raise ValueError("模板名称不能为空")

        existing = next((t for t in self._templates if t.name == name), None)
        if existing:
            existing.settings = settings.copy()
        else:
            is_default = not self._templates
            self._templates.append(TemplateRecord(name, settings.copy(), is_default))
        self._save()
        return next(t for t in self._templates if t.name == name).copy()

    def delete_template(self, name: str) -> None:
        name = name.strip()
        self._templates = [t for t in self._templates if t.name != name]
        if self._templates and not any(t.is_default for t in self._templates):
            self._templates[0].is_default = True
        self._save()

    def rename_template(self, old_name: str, new_name: str) -> None:
        old_name = old_name.strip()
        new_name = new_name.strip()
        if not new_name:
            raise ValueError("新的模板名称不能为空")
        if any(t.name == new_name for t in self._templates if t.name != old_name):
            raise ValueError("已存在同名模板")
        target = next((t for t in self._templates if t.name == old_name), None)
        if not target:
            raise ValueError("找不到指定模板")
        target.name = new_name
        self._save()

    def set_default(self, name: str) -> None:
        updated = False
        for record in self._templates:
            if record.name == name:
                record.is_default = True
                updated = True
            else:
                record.is_default = False
        if not updated:
            raise ValueError("找不到指定模板")
        self._save()

    def load_last_settings(self) -> Optional[WatermarkSettings]:
        return self._last_settings.copy() if self._last_settings else None

    def save_last_settings(self, settings: WatermarkSettings) -> None:
        snapshot = settings.copy()
        if self._last_settings and self._last_settings.serialize() == snapshot.serialize():
            return
        self._last_settings = snapshot
        self._save()

    # ------------------------------------------------------------------
    # Internal helpers
    def _load(self) -> None:
        if not self.storage_path.exists():
            self._templates = []
            self._last_settings = None
            return
        try:
            raw = self.storage_path.read_text(encoding="utf-8")
            data = json.loads(raw) if raw else {}
        except Exception:
            self._templates = []
            self._last_settings = None
            return

        templates_payload = data.get("templates", [])
        self._templates = [TemplateRecord.deserialize(item) for item in templates_payload]
        last_settings_payload = data.get("last_settings")
        if isinstance(last_settings_payload, dict):
            try:
                self._last_settings = WatermarkSettings.deserialize(last_settings_payload)
            except Exception:
                self._last_settings = None
        else:
            self._last_settings = None

    def _save(self) -> None:
        payload = {
            "templates": [record.serialize() for record in self._templates],
            "last_settings": self._last_settings.serialize() if self._last_settings else None,
        }
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.storage_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
