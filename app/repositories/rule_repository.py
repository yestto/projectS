from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Protocol

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLogModel
from app.models.rule import Rule, RuleModel, RuleStatus, rule_from_record

logger = logging.getLogger(__name__)


class EmbeddingProvider(Protocol):
    async def embed_text(self, text: str) -> List[float]:
        ...


@dataclass(frozen=True)
class FileState:
    content_hash: str
    mtime: float
    rule_id: str
    version: str
    status: str


class RuleRepository:
    def __init__(
        self,
        session_factory: Callable[[], AsyncSession],
        rules_dir: Path | str,
        embedder: Optional[EmbeddingProvider] = None,
        poll_interval: float = 2.0,
        vector_search_limit: int = 5,
    ) -> None:
        self._session_factory = session_factory
        self._rules_dir = Path(rules_dir)
        self._embedder = embedder
        self._poll_interval = poll_interval
        self._vector_search_limit = vector_search_limit
        self._file_index: Dict[Path, FileState] = {}
        self._reload_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

        if not self._rules_dir.exists():
            raise FileNotFoundError(f"Rules directory not found: {self._rules_dir}")

    async def load_rules_from_disk(self) -> None:
        await self.refresh_from_disk(force=True)

    async def refresh_from_disk(self, force: bool = False) -> None:
        files = sorted(self._rules_dir.glob("*.json"))
        current_index: Dict[Path, FileState] = {}
        changes: List[tuple[str, Any, Path, Optional[FileState]]] = []

        for path in files:
            content_hash, mtime = self._hash_file(path)
            previous = self._file_index.get(path)
            if not force and previous and previous.content_hash == content_hash:
                current_index[path] = previous
                continue

            rule = self._load_rule_file(path)
            state = FileState(
                content_hash=content_hash,
                mtime=mtime,
                rule_id=rule.rule_id,
                version=rule.version,
                status=rule.status.value,
            )
            current_index[path] = state
            changes.append(("upsert", rule, path, previous))

        removed_paths = set(self._file_index.keys()) - set(current_index.keys())
        for path in removed_paths:
            previous = self._file_index[path]
            changes.append(("remove", previous, path, None))

        if not changes:
            self._file_index = current_index
            return

        async with self._session_factory() as session:
            for action, payload, path, previous in changes:
                if action == "upsert":
                    await self._upsert_rule(session, payload, path, previous)
                else:
                    await self._deprecate_rule(session, payload.rule_id, path)
            await session.commit()

        self._file_index = current_index

    async def start_hot_reload(self) -> None:
        if self._reload_task and not self._reload_task.done():
            return
        self._stop_event.clear()
        self._reload_task = asyncio.create_task(self._reload_loop())

    async def stop_hot_reload(self) -> None:
        if not self._reload_task:
            return
        self._stop_event.set()
        self._reload_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._reload_task

    async def get_rule_by_id(self, rule_id: str) -> Rule:
        async with self._session_factory() as session:
            record = await session.get(RuleModel, rule_id)
            if record is None:
                raise KeyError(f"Rule not found: {rule_id}")
            return rule_from_record(record)

    async def search_rules_by_intent(self, intent: str, entities: Dict[str, Any]) -> List[Rule]:
        async with self._session_factory() as session:
            dialect = session.get_bind().dialect.name
            vector_available = callable(
                getattr(RuleModel.embedding, "cosine_distance", None)
            )
            if self._embedder is not None and dialect == "postgresql" and vector_available:
                return await self._vector_search(session, intent, entities)

            stmt = select(RuleModel).where(RuleModel.status == RuleStatus.active.value)
            result = await session.execute(stmt)
            records = result.scalars().all()
            return [
                rule_from_record(record)
                for record in records
                if record.definition.get("trigger_conditions", {}).get("intent") == intent
            ]

    async def get_active_rules(self) -> List[Rule]:
        async with self._session_factory() as session:
            stmt = select(RuleModel).where(RuleModel.status == RuleStatus.active.value)
            result = await session.execute(stmt)
            return [rule_from_record(record) for record in result.scalars().all()]

    async def _vector_search(
        self, session: AsyncSession, intent: str, entities: Dict[str, Any]
    ) -> List[Rule]:
        query_text = self._build_query_text(intent, entities)
        embedding = await self._embedder.embed_text(query_text)

        stmt = (
            select(RuleModel)
            .where(RuleModel.status == RuleStatus.active.value)
            .where(RuleModel.embedding.is_not(None))
            .order_by(RuleModel.embedding.cosine_distance(embedding))
            .limit(self._vector_search_limit)
        )
        result = await session.execute(stmt)
        return [rule_from_record(record) for record in result.scalars().all()]

    async def _upsert_rule(
        self,
        session: AsyncSession,
        rule: Rule,
        path: Path,
        previous: Optional[FileState],
    ) -> None:
        if previous and previous.rule_id != rule.rule_id:
            await self._deprecate_rule(session, previous.rule_id, path)

        existing = await session.get(RuleModel, rule.rule_id)
        action = "rule_created" if existing is None else "rule_updated"

        embedding = await self._build_rule_embedding(rule)
        record = RuleModel(
            rule_id=rule.rule_id,
            version=rule.version,
            status=rule.status.value,
            definition=rule.model_dump(mode="json"),
            embedding=embedding,
            created_by=rule.created_by,
        )
        await session.merge(record)

        await self._log_audit(
            session,
            action=action,
            rule=rule,
            source_path=path,
            details={"version": rule.version, "status": rule.status.value},
        )

    async def _deprecate_rule(self, session: AsyncSession, rule_id: str, path: Path) -> None:
        stmt = (
            update(RuleModel)
            .where(RuleModel.rule_id == rule_id)
            .values(status=RuleStatus.deprecated.value)
        )
        await session.execute(stmt)
        await self._log_audit(
            session,
            action="rule_removed",
            rule_id=rule_id,
            source_path=path,
            details={"status": RuleStatus.deprecated.value},
        )

    async def _log_audit(
        self,
        session: AsyncSession,
        action: str,
        source_path: Path,
        details: Dict[str, Any],
        rule: Optional[Rule] = None,
        rule_id: Optional[str] = None,
    ) -> None:
        audit = AuditLogModel(
            request_id=uuid.uuid4(),
            user_id=rule.created_by if rule else "system",
            action=action,
            resource_type="rule",
            resource_id=rule.rule_id if rule else rule_id,
            details={"source": str(source_path), **details},
        )
        session.add(audit)

    async def _build_rule_embedding(self, rule: Rule) -> Optional[List[float]]:
        if self._embedder is None:
            return None
        parts: List[str] = [rule.trigger_conditions.intent]
        if rule.description:
            parts.append(rule.description)
        if rule.tags:
            parts.extend(rule.tags)
        text = " ".join(parts)
        return await self._embedder.embed_text(text)

    def _build_query_text(self, intent: str, entities: Dict[str, Any]) -> str:
        parts = [intent]
        for key, value in sorted(entities.items()):
            if value is not None:
                parts.append(f"{key}:{value}")
        return " ".join(parts)

    def _load_rule_file(self, path: Path) -> Rule:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Rule.model_validate(data)

    def _hash_file(self, path: Path) -> tuple[str, float]:
        content = path.read_bytes()
        return hashlib.sha256(content).hexdigest(), path.stat().st_mtime

    async def _reload_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.refresh_from_disk()
            except Exception:
                logger.exception("Rule hot reload failed")
            await asyncio.sleep(self._poll_interval)
