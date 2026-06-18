"""Append-only local state used for standalone tests and demo transcripts."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from .protocol import ASAPModel, AuditEvent, WorkerResult


class LocalTranscript:
    """JSONL transcript for local smoke tests.

    Band is the real collaboration layer in deployment. This local transcript lets
    each agent be tested independently and gives Reporter input during offline demos.
    """

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, item: ASAPModel | dict) -> None:
        payload = item.to_dict() if isinstance(item, ASAPModel) else item
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def append_event(self, event: AuditEvent) -> None:
        self.append({"record_type": "audit_event", **event.to_dict()})

    def append_result(self, result: WorkerResult) -> None:
        self.append({"record_type": "worker_result", **result.to_dict()})

    def read_all(self) -> list[dict]:
        if not self.path.exists():
            return []
        rows: list[dict] = []
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rows.append(json.loads(line))
        return rows

    def extend(self, items: Iterable[ASAPModel | dict]) -> None:
        for item in items:
            self.append(item)
