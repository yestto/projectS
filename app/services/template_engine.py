from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict

from app.services.sql_validator import SQLValidator


@dataclass(frozen=True)
class Template:
    template_id: str
    version: str
    description: str
    parameters: Dict[str, str]
    sql: str
    metadata: Dict[str, Any]


class TemplateEngine:
    def __init__(self, templates_dir: Path | str) -> None:
        self._templates_dir = Path(templates_dir)
        self._cache: Dict[str, Template] = {}
        self._validator = SQLValidator()

    def load_template(self, template_id: str) -> Template:
        if template_id in self._cache:
            return self._cache[template_id]

        path = self._templates_dir / f"{template_id}.sql"
        if not path.exists():
            raise FileNotFoundError(f"SQL template not found: {path}")

        content = path.read_text(encoding="utf-8")
        meta, sql = self._split_metadata(content)
        template = Template(
            template_id=meta["template_id"],
            version=meta.get("version", "v1"),
            description=meta.get("description", ""),
            parameters=meta.get("parameters", {}),
            metadata=meta,
            sql=sql.strip(),
        )
        self._cache[template_id] = template
        return template

    def render(self, template_id: str, params: Dict[str, Any]) -> str:
        template = self.load_template(template_id)
        self._validator.validate_parameters(template, params)
        self._validator.lint_sql(template.sql)
        return template.sql

    def _split_metadata(self, content: str) -> tuple[Dict[str, Any], str]:
        start = content.find("/*")
        end = content.find("*/")
        if start == -1 or end == -1 or end < start:
            raise ValueError("Template metadata block not found")
        meta_text = content[start + 2 : end].strip()
        meta = json.loads(meta_text)
        sql = content[end + 2 :]
        return meta, sql
