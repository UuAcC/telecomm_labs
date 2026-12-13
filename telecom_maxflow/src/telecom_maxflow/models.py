from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any


@dataclass(slots=True)
class NetworkNode:
    id: str
    name: str
    x: float = 0.0
    y: float = 0.0


@dataclass(slots=True)
class NetworkEdge:
    id: str
    source: str
    target: str
    capacity: float


@dataclass(slots=True)
class NetworkModel:
    nodes: list[NetworkNode] = field(default_factory=list)
    edges: list[NetworkEdge] = field(default_factory=list)
    source_id: str | None = None
    sink_id: str | None = None
    name: str = "Новый проект"

    def node_by_id(self, node_id: str) -> NetworkNode:
        for node in self.nodes:
            if node.id == node_id:
                return node
        raise KeyError(f"Узел с идентификатором {node_id!r} не найден")

    def edge_by_id(self, edge_id: str) -> NetworkEdge:
        for edge in self.edges:
            if edge.id == edge_id:
                return edge
        raise KeyError(f"Линия с идентификатором {edge_id!r} не найдена")

    def next_node_id(self) -> str:
        used = {node.id for node in self.nodes}
        i = 1
        while f"N{i}" in used:
            i += 1
        return f"N{i}"

    def next_edge_id(self) -> str:
        used = {edge.id for edge in self.edges}
        i = 1
        while f"E{i}" in used:
            i += 1
        return f"E{i}"

    def validate(self) -> list[str]:
        errors: list[str] = []
        node_ids = [n.id for n in self.nodes]
        edge_ids = [e.id for e in self.edges]
        if any(not value or not value.strip() for value in node_ids):
            errors.append("Идентификаторы узлов не должны быть пустыми.")
        if len(node_ids) != len(set(node_ids)):
            errors.append("Идентификаторы узлов должны быть уникальными.")
        if any(not value or not value.strip() for value in edge_ids):
            errors.append("Идентификаторы линий не должны быть пустыми.")
        if len(edge_ids) != len(set(edge_ids)):
            errors.append("Идентификаторы линий должны быть уникальными.")
        node_set = set(node_ids)
        if self.source_id is None or self.source_id not in node_set:
            errors.append("Необходимо назначить существующий начальный узел (источник).")
        if self.sink_id is None or self.sink_id not in node_set:
            errors.append("Необходимо назначить существующий конечный узел (сток).")
        if self.source_id is not None and self.source_id == self.sink_id:
            errors.append("Начальный и конечный узлы не должны совпадать.")

        for node in self.nodes:
            if not node.name.strip():
                errors.append(f"Узел {node.id}: название не должно быть пустым.")
            if not math.isfinite(node.x) or not math.isfinite(node.y):
                errors.append(f"Узел {node.id}: координаты должны быть конечными числами.")

        for edge in self.edges:
            if edge.source not in node_set or edge.target not in node_set:
                errors.append(f"Линия {edge.id}: указан несуществующий узел.")
            if edge.source == edge.target:
                errors.append(f"Линия {edge.id}: соединение узла с самим собой запрещено.")
            if not math.isfinite(edge.capacity) or edge.capacity < 0:
                errors.append(f"Линия {edge.id}: пропускная способность должна быть конечной и неотрицательной.")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "format_version": 1,
            "name": self.name,
            "source_id": self.source_id,
            "sink_id": self.sink_id,
            "nodes": [asdict(node) for node in self.nodes],
            "edges": [asdict(edge) for edge in self.edges],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NetworkModel":
        if not isinstance(data, dict):
            raise ValueError("Корень JSON должен быть объектом.")
        nodes_data = data.get("nodes", [])
        edges_data = data.get("edges", [])
        if not isinstance(nodes_data, list) or not isinstance(edges_data, list):
            raise ValueError("Поля nodes и edges должны быть массивами.")
        nodes = [
            NetworkNode(
                id=str(item["id"]),
                name=str(item.get("name", item["id"])),
                x=float(item.get("x", 0.0)),
                y=float(item.get("y", 0.0)),
            )
            for item in nodes_data
        ]
        edges = [
            NetworkEdge(
                id=str(item["id"]),
                source=str(item["source"]),
                target=str(item["target"]),
                capacity=float(item["capacity"]),
            )
            for item in edges_data
        ]
        model = cls(
            nodes=nodes,
            edges=edges,
            source_id=data.get("source_id"),
            sink_id=data.get("sink_id"),
            name=str(data.get("name", "Загруженный проект")),
        )
        errors = model.validate()
        # Проекты можно открыть даже до назначения истока и стока: это удобно при редактировании.
        structural_errors = [
            error for error in errors
            if "начальный узел" not in error and "конечный узел" not in error
        ]
        if structural_errors:
            raise ValueError("Некорректный проект:\n" + "\n".join(structural_errors))
        return model
