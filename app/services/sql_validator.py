from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, Iterable, TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.template_engine import Template

try:
    import sqlfluff
except Exception:  # pragma: no cover - optional dependency
    sqlfluff = None


class SQLValidator:
    _sql_keywords = re.compile(
        r"\b(drop|delete|insert|update|alter|truncate|grant|revoke)\b",
        re.IGNORECASE,
    )

    def validate_parameters(self, template: "Template", params: Dict[str, Any]) -> None:
        required = set(template.parameters.keys())
        missing = required - set(params.keys())
        if missing:
            raise ValueError(f"Missing parameters: {sorted(missing)}")

        for key, expected_type in template.parameters.items():
            self._validate_param(key, expected_type, params.get(key), template)

    def lint_sql(self, sql: str) -> None:
        if sqlfluff is None:
            return
        linter = sqlfluff.core.Linter()
        lint_result = linter.lint_string(sql)
        if lint_result.get_violations():
            raise ValueError("SQL linting failed")

    def reject_sql_keywords(self, value: str) -> None:
        if self._sql_keywords.search(value):
            raise ValueError("SQL keyword detected in parameter")

    def _validate_param(
        self, key: str, expected_type: str, value: Any, template: "Template"
    ) -> None:
        if expected_type == "str":
            if not isinstance(value, str):
                raise TypeError(f"{key} must be str")
            self.reject_sql_keywords(value)
        elif expected_type == "int":
            if not isinstance(value, int):
                raise TypeError(f"{key} must be int")
        elif expected_type == "float":
            if not isinstance(value, (float, int)):
                raise TypeError(f"{key} must be float")
        elif expected_type == "date":
            if not isinstance(value, date):
                raise TypeError(f"{key} must be date")
        elif expected_type.startswith("list"):
            if not isinstance(value, list):
                raise TypeError(f"{key} must be list")
            for item in value:
                if not isinstance(item, (str, int)):
                    raise TypeError(f"{key} list items must be str or int")
                if isinstance(item, str):
                    self.reject_sql_keywords(item)
        elif expected_type == "identifier":
            if not isinstance(value, str):
                raise TypeError(f"{key} must be identifier")
            allowed = template.metadata.get("allowed_identifiers", [])
            if allowed and value not in allowed:
                raise ValueError(f"{key} is not in allowed identifiers")
            self.reject_sql_keywords(value)
        else:
            raise ValueError(f"Unknown parameter type: {expected_type}")

        whitelist_key = template.metadata.get("whitelist", {}).get(key)
        if whitelist_key and value not in whitelist_key:
            raise ValueError(f"{key} is not in whitelist")

    @staticmethod
    def enforce_row_limit(sql: str, limit: int) -> str:
        if re.search(r"\blimit\b", sql, re.IGNORECASE):
            return sql
        return f"SELECT * FROM ({sql}) AS limited_query LIMIT {limit}"
