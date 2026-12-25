"""In-memory repository adapter (handy for tests and ephemeral demos)."""

from __future__ import annotations

import json
from typing import Any

from ontologyflow.core.model import StudioSnapshot
from ontologyflow.repository.base import StudioRepository


class MemoryRepository(StudioRepository):
    backend_name = "memory"

    def __init__(self, snapshot: StudioSnapshot | None = None):
        self._payload: str | None = None
        self._settings: dict[str, Any] = {}
        self.save_count = 0
        if snapshot is not None:
            self.save_snapshot(snapshot)

    def load_snapshot(self) -> StudioSnapshot | None:
        if self._payload is None:
            return None
        return StudioSnapshot.from_dict(json.loads(self._payload))

    def save_snapshot(self, snapshot: StudioSnapshot) -> None:
        self._payload = json.dumps(snapshot.to_dict(), ensure_ascii=False)
        self.save_count += 1

    def describe(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        if self._payload:
            data = json.loads(self._payload)
            classes = data.get("classes", [])
            instances = data.get("instances", [])
            flows = data.get("flows", [])
            counts = {
                "classes": len(classes),
                "class_attributes": sum(len(c.get("attributes", [])) for c in classes),
                "instances": len(instances),
                "instance_values": sum(len(i.get("values", {})) for i in instances),
                "flows": len(flows),
                "flow_nodes": sum(len(f.get("nodes", [])) for f in flows),
                "flow_edges": sum(len(f.get("edges", [])) for f in flows),
            }
        return {
            "backend": self.backend_name,
            "location": "（进程内存，不落盘）",
            "engine": "in-memory JSON",
            "size_bytes": len(self._payload.encode("utf-8")) if self._payload else 0,
            "counts": counts,
            "normalized": False,
        }

    def load_settings(self) -> dict[str, Any]:
        return dict(self._settings)

    def save_settings(self, settings: dict[str, Any]) -> None:
        self._settings = dict(settings)
