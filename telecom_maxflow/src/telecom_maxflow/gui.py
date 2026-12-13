from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QDoubleSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from .lp import LinearProgram
from .models import NetworkEdge, NetworkModel, NetworkNode
from .project_io import load_project, save_project
from .simplex import SimplexIteration
from .solver import NetworkSolution, solve_network


class NodeDialog(QDialog):
    def __init__(self, parent=None, node: NetworkNode | None = None, default_id: str = "N1"):
        super().__init__(parent)
        self.setWindowTitle("Параметры узла")
        layout = QFormLayout(self)
        self.id_edit = QLineEdit(node.id if node else default_id)
        self.name_edit = QLineEdit(node.name if node else f"Узел {default_id}")
        layout.addRow("Идентификатор:", self.id_edit)
        layout.addRow("Название:", self.name_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def values(self) -> tuple[str, str]:
        return self.id_edit.text().strip(), self.name_edit.text().strip()


class EdgeDialog(QDialog):
    def __init__(self, parent, model: NetworkModel, edge: NetworkEdge | None = None):
        super().__init__(parent)
        self.setWindowTitle("Параметры линии связи")
        layout = QFormLayout(self)
        self.id_edit = QLineEdit(edge.id if edge else model.next_edge_id())
        self.source_combo = QComboBox()
        self.target_combo = QComboBox()
        for node in model.nodes:
            label = f"{node.id} — {node.name}"
            self.source_combo.addItem(label, node.id)
            self.target_combo.addItem(label, node.id)
        self.capacity_spin = QDoubleSpinBox()
        self.capacity_spin.setRange(0.0, 1e15)
        self.capacity_spin.setDecimals(6)
        self.capacity_spin.setSingleStep(10.0)
        self.capacity_spin.setSuffix(" Мбит/с")
        if edge:
            self._select_data(self.source_combo, edge.source)
            self._select_data(self.target_combo, edge.target)
            self.capacity_spin.setValue(edge.capacity)
        elif model.nodes:
            self.target_combo.setCurrentIndex(1 if self.target_combo.count() > 1 else 0)
        layout.addRow("Идентификатор:", self.id_edit)
        layout.addRow("Начальный узел:", self.source_combo)
        layout.addRow("Конечный узел:", self.target_combo)
        layout.addRow("Пропускная способность:", self.capacity_spin)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    @staticmethod
    def _select_data(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def values(self) -> tuple[str, str, str, float]:
        return (
            self.id_edit.text().strip(),
            str(self.source_combo.currentData()),
            str(self.target_combo.currentData()),
            float(self.capacity_spin.value()),
        )


class NodeGraphicsItem(QGraphicsEllipseItem):
    def __init__(self, node: NetworkNode, role: str, moved_callback, double_click_callback):
        super().__init__(-34, -25, 68, 50)
        self.node_id = node.id
        self._moved_callback = moved_callback
        self._double_click_callback = double_click_callback
        self._notify = False
        self.setPos(QPointF(node.x, node.y))
        self.setZValue(2)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        if role == "source":
            fill, border = QColor("#d9f4e3"), QColor("#16834a")
        elif role == "sink":
            fill, border = QColor("#fde2e2"), QColor("#c0392b")
        else:
            fill, border = QColor("#e7eefb"), QColor("#42689f")
        self.setBrush(QBrush(fill))
        self.setPen(QPen(border, 2.2))
        text = QGraphicsSimpleTextItem(f"{node.id}\n{node.name}", self)
        text.setFont(QFont("Sans Serif", 8, QFont.Weight.DemiBold))
        text.setBrush(QBrush(QColor("#172033")))
        rect = text.boundingRect()
        text.setPos(-rect.width() / 2, -rect.height() / 2)
        self._notify = True

    def itemChange(self, change, value):
        result = super().itemChange(change, value)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged and self._notify:
            self._moved_callback(self.node_id, value)
        return result

    def mouseDoubleClickEvent(self, event):
        self._double_click_callback("node", self.node_id)
        event.accept()


class ConnectionGraphicsItem(QGraphicsLineItem):
    def __init__(self, edge: NetworkEdge, source_item: NodeGraphicsItem, target_item: NodeGraphicsItem,
                 parallel_offset: float, double_click_callback):
        super().__init__()
        self.edge_id = edge.id
        self.source_item = source_item
        self.target_item = target_item
        self.capacity = edge.capacity
        self.flow: float | None = None
        self.parallel_offset = parallel_offset
        self._double_click_callback = double_click_callback
        self.label = QGraphicsSimpleTextItem()
        self.label.setFont(QFont("Sans Serif", 8))
        self.label.setZValue(1)
        self.setZValue(0)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setPen(QPen(QColor("#64748b"), 2.0))
        self.update_geometry()

    def update_geometry(self):
        p1 = self.source_item.scenePos()
        p2 = self.target_item.scenePos()
        dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return
        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        offset = self.parallel_offset
        start = QPointF(p1.x() + ux * 35 + px * offset, p1.y() + uy * 26 + py * offset)
        end = QPointF(p2.x() - ux * 35 + px * offset, p2.y() - uy * 26 + py * offset)
        self.setLine(start.x(), start.y(), end.x(), end.y())
        line = self.line()
        midpoint = line.pointAt(0.5)
        self.label.setText(self._label_text())
        label_rect = self.label.boundingRect()
        self.label.setPos(midpoint.x() - label_rect.width() / 2 + px * 8,
                          midpoint.y() - label_rect.height() / 2 + py * 8)

    def _label_text(self) -> str:
        if self.flow is None:
            return f"{self.capacity:g}"
        return f"{self.flow:g} / {self.capacity:g}"

    def set_result(self, flow: float, cut_member: bool = False):
        self.flow = flow
        if cut_member:
            color = QColor("#b45309")
            width = 3.8
        elif flow > 1e-8:
            color = QColor("#15803d")
            width = 3.0
        else:
            color = QColor("#94a3b8")
            width = 1.5
        if self.capacity > 1e-8 and flow >= self.capacity - 1e-7:
            color = QColor("#b91c1c")
            width = 3.8
        self.setPen(QPen(color, width))
        self.label.setText(self._label_text())
        self.label.setBrush(QBrush(color.darker(115)))
        rect = self.label.boundingRect()
        line = self.line()
        mid = line.pointAt(0.5)
        self.label.setPos(mid.x() - rect.width() / 2, mid.y() - rect.height() / 2 - 12)
        self.update()

    def boundingRect(self):
        return super().boundingRect().adjusted(-11, -11, 11, 11)

    def shape(self):
        path = QPainterPath()
        line = self.line()
        path.moveTo(line.p1())
        path.lineTo(line.p2())
        stroker = QPainterPathStroker()
        stroker.setWidth(12.0)
        return stroker.createStroke(path)

    def paint(self, painter: QPainter, option, widget=None):
        super().paint(painter, option, widget)
        painter.save()
        line = self.line()
        dx = line.dx()
        dy = line.dy()
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return
        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        end = line.p2()
        size = 10.0
        arrow = QPolygonF([
            end,
            QPointF(end.x() - ux * size + px * size * 0.55, end.y() - uy * size + py * size * 0.55),
            QPointF(end.x() - ux * size - px * size * 0.55, end.y() - uy * size - py * size * 0.55),
        ])
        painter.setBrush(self.pen().color())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPolygon(arrow)
        painter.restore()

    def mouseDoubleClickEvent(self, event):
        self._double_click_callback("edge", self.edge_id)
        event.accept()


class NetworkScene(QGraphicsScene):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.node_items: dict[str, NodeGraphicsItem] = {}
        self.edge_items: dict[str, ConnectionGraphicsItem] = {}
        self.model: NetworkModel | None = None
        self.on_node_moved = None
        self.on_double_click = None

    def draw_model(self, model: NetworkModel, solution: NetworkSolution | None = None):
        self.clear()
        self.node_items.clear()
        self.edge_items.clear()
        self.model = model
        # Группируем линии по неупорядоченной паре узлов, чтобы прямое и
        # обратное направления рисовались раздельно, а параллельные дуги не сливались.
        groups: dict[tuple[str, str], list[NetworkEdge]] = {}
        for edge in model.edges:
            pair = tuple(sorted((edge.source, edge.target)))
            groups.setdefault(pair, []).append(edge)
        for node in model.nodes:
            role = "source" if node.id == model.source_id else "sink" if node.id == model.sink_id else "normal"
            item = NodeGraphicsItem(
                node, role,
                lambda node_id, pos: self.on_node_moved(node_id, pos) if self.on_node_moved else None,
                lambda kind, item_id: self.on_double_click(kind, item_id) if self.on_double_click else None,
            )
            self.node_items[node.id] = item
            self.addItem(item)
        for edge in model.edges:
            pair = tuple(sorted((edge.source, edge.target)))
            parallel = groups[pair]
            index = parallel.index(edge)
            offset = (index - (len(parallel) - 1) / 2) * 18.0
            if edge.source != pair[0]:
                offset = -offset
            item = ConnectionGraphicsItem(
                edge, self.node_items[edge.source], self.node_items[edge.target], offset,
                lambda kind, item_id: self.on_double_click(kind, item_id) if self.on_double_click else None,
            )
            self.edge_items[edge.id] = item
            self.addItem(item)
            self.addItem(item.label)
        self.setSceneRect(-100, -100, 1200, 800)
        if solution:
            for edge_id, item in self.edge_items.items():
                item.set_result(solution.edge_flows.get(edge_id, 0.0), edge_id in solution.min_cut.edge_ids)

    def update_connections_for(self, node_id: str):
        if not self.model:
            return
        for edge in self.model.edges:
            if edge.source == node_id or edge.target == node_id:
                item = self.edge_items.get(edge.id)
                if item:
                    item.update_geometry()


class ZoomGraphicsView(QGraphicsView):
    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setBackgroundBrush(QBrush(QColor("#f8fafc")))

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)


class ResultsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.summary = QLabel("Расчёт ещё не выполнен.")
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet("font-size: 15px; font-weight: 600; padding: 8px;")
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["ID", "Направление", "Ёмкость", "Поток", "Загрузка", "Состояние"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)
        self.details = QTextBrowser()
        self.details.setMinimumHeight(190)
        layout.addWidget(self.details)

    def clear(self):
        self.summary.setText("Результаты отсутствуют или устарели. Выполните расчёт.")
        self.table.setRowCount(0)
        self.details.clear()

    def show_solution(self, model: NetworkModel, solution: NetworkSolution):
        self.summary.setText(f"Максимальная пропускная способность: {solution.max_flow:.6g} Мбит/с")
        self.table.setRowCount(len(model.edges))
        for row, edge in enumerate(model.edges):
            flow = solution.edge_flows[edge.id]
            load = solution.utilization[edge.id]
            if edge.capacity <= 1e-9:
                load_text = "—" if flow <= 1e-9 else "не определена"
            else:
                load_text = f"{load:.2f}%"
            if flow <= 1e-8:
                state = "Не используется"
            elif edge.capacity > 1e-9 and flow >= edge.capacity - 1e-7:
                state = "На пределе"
            else:
                state = "Задействована"
            values = [
                edge.id,
                f"{edge.source} → {edge.target}",
                f"{edge.capacity:g}",
                f"{flow:.6g}",
                load_text,
                state,
            ]
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(value))
        self.table.resizeColumnsToContents()

        used_edges = [edge.id for edge in model.edges if solution.edge_flows[edge.id] > 1e-8]
        unused_edges = [edge.id for edge in model.edges if solution.edge_flows[edge.id] <= 1e-8]
        full_edges = [
            edge.id for edge in model.edges
            if edge.capacity > 1e-8 and solution.edge_flows[edge.id] >= edge.capacity - 1e-7
        ]
        route_lines = [
            "АНАЛИЗ СЕТИ",
            f"Задействовано линий: {len(used_edges)} из {len(model.edges)}.",
            f"Используемые линии: {', '.join(used_edges) or '—'}",
            f"Неиспользуемые линии: {', '.join(unused_edges) or '—'}",
            f"Линии с полной загрузкой: {', '.join(full_edges) or '—'}",
            "",
            "РАЗЛОЖЕНИЕ ПО МАРШРУТАМ",
        ]
        if solution.routes:
            for i, route in enumerate(solution.routes, start=1):
                route_lines.append(f"Маршрут {i}: {' → '.join(route.node_ids)} — {route.amount:.6g} Мбит/с")
        else:
            route_lines.append("Положительные маршруты источник—сток не найдены.")
        route_lines.append(f"Сумма потоков по маршрутам: {sum(route.amount for route in solution.routes):.6g} Мбит/с")
        if solution.cycles:
            route_lines.append("\nЦИРКУЛЯЦИОННЫЕ ЦИКЛЫ")
            for i, cycle in enumerate(solution.cycles, start=1):
                route_lines.append(f"Цикл {i}: {' → '.join(cycle.edge_ids)} — {cycle.amount:.6g} Мбит/с")
        cut = solution.min_cut
        route_lines.extend([
            "\nМИНИМАЛЬНЫЙ РАЗРЕЗ",
            f"Сторона источника: {', '.join(sorted(cut.source_side)) or '—'}",
            f"Сторона стока: {', '.join(sorted(cut.sink_side)) or '—'}",
            f"Линии разреза: {', '.join(cut.edge_ids) or '—'}",
            f"Ёмкость разреза: {cut.capacity:.6g} Мбит/с",
        ])
        route_lines.append("\nПРОВЕРКА ОГРАНИЧЕНИЙ")
        if solution.validation_issues:
            route_lines.extend("ОШИБКА: " + issue for issue in solution.validation_issues)
        else:
            route_lines.append("Все балансы, ограничения ёмкости и равенство с минимальным разрезом проверены.")
        self.details.setPlainText("\n".join(route_lines))


class SolutionTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.model_text = QTextBrowser()
        self.model_text.setMaximumHeight(210)
        layout.addWidget(self.model_text)
        controls = QHBoxLayout()
        self.prev_button = QPushButton("◀ Предыдущая")
        self.next_button = QPushButton("Следующая ▶")
        self.all_button = QPushButton("Показать полный ход решения")
        self.counter = QLabel("Итераций нет")
        controls.addWidget(self.prev_button)
        controls.addWidget(self.next_button)
        controls.addWidget(self.all_button)
        controls.addStretch(1)
        controls.addWidget(self.counter)
        layout.addLayout(controls)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        layout.addWidget(self.slider)
        self.iteration_view = QTextBrowser()
        self.iteration_view.setFont(QFont("Consolas", 9))
        layout.addWidget(self.iteration_view)
        self.iterations: list[SimplexIteration] = []
        self.lp: LinearProgram | None = None
        self._labels_phase1: list[str] = []
        self._labels_phase2: list[str] = []
        self.slider.valueChanged.connect(self.show_iteration)
        self.prev_button.clicked.connect(lambda: self.slider.setValue(max(0, self.slider.value() - 1)))
        self.next_button.clicked.connect(lambda: self.slider.setValue(min(self.slider.maximum(), self.slider.value() + 1)))
        self.all_button.clicked.connect(self.show_all)

    def clear(self):
        self.model_text.clear()
        self.iteration_view.clear()
        self.iterations = []
        self.lp = None
        self.slider.setRange(0, 0)
        self.counter.setText("Итераций нет")

    def set_solution(self, model: NetworkModel, solution: NetworkSolution):
        self.lp = solution.lp
        self.iterations = solution.simplex.iterations
        slack_names = [f"s{i + 1}" for i in range(len(model.edges))]
        artificial_names = [f"a{i + 1}" for i in range(len(solution.lp.equality_labels))]
        self._labels_phase1 = solution.lp.variable_names + slack_names + artificial_names
        self._labels_phase2 = solution.lp.variable_names + slack_names
        matrix_lines = [solution.lp.describe(), "", "Матрица A_ub (ограничения ёмкости):"]
        matrix_lines.append(np.array2string(solution.lp.A_ub, precision=4, suppress_small=True))
        matrix_lines.append("Вектор b_ub:")
        matrix_lines.append(np.array2string(solution.lp.b_ub, precision=4, suppress_small=True))
        matrix_lines.append("Матрица A_eq (балансы узлов):")
        matrix_lines.append(np.array2string(solution.lp.A_eq, precision=4, suppress_small=True))
        matrix_lines.append("Вектор b_eq:")
        matrix_lines.append(np.array2string(solution.lp.b_eq, precision=4, suppress_small=True))
        matrix_lines.extend([
            "",
            f"Результат фазы I: {solution.simplex.phase1_objective:.8g} (для допустимого решения должен быть 0).",
            f"Итог: F = {solution.max_flow:.8g} Мбит/с.",
            f"Базис: {', '.join(solution.simplex.basis) or '—'}",
        ])
        self.model_text.setPlainText("\n".join(matrix_lines))
        self.slider.setRange(0, max(0, len(self.iterations) - 1))
        self.counter.setText(f"Шагов: {len(self.iterations)}")
        self.show_iteration(0)

    def _format_iteration(self, index: int) -> str:
        step = self.iterations[index]
        labels = self._labels_phase1 if step.phase == "Фаза I" else self._labels_phase2
        lines = [f"{step.phase} — запись {step.number}", "=" * 72]
        if step.note:
            lines.append(step.note)
        lines.append(f"Текущий базис: {', '.join(step.basis) or '—'}")
        if step.entering:
            lines.append(f"Входящая переменная: {step.entering}")
        if step.leaving:
            lines.append(f"Выходящая переменная: {step.leaving}")
        if step.pivot is not None:
            lines.append(f"Разрешающий элемент: {step.pivot:.8g}")
        lines.append(f"Значение целевой функции: {step.objective:.8g}")
        if step.reduced_costs:
            lines.append("Оценки небазисных переменных:")
            lines.append("  " + ", ".join(f"{name}={value:.5g}" for name, value in step.reduced_costs))
        lines.append("\nСимплекс-таблица (последний столбец — свободные члены):")
        tableau = step.tableau
        headers = labels[:len(tableau[0])] if tableau else labels
        lines.append("Базис | " + " | ".join(headers) + " | b")
        for row_index, row in enumerate(tableau):
            basis_name = step.basis[row_index] if row_index < len(step.basis) else "?"
            coeffs = " | ".join(f"{value:9.4g}" for value in row)
            rhs = step.rhs[row_index] if row_index < len(step.rhs) else 0.0
            lines.append(f"{basis_name:6s} | {coeffs} | {rhs:9.4g}")
        return "\n".join(lines)

    def show_iteration(self, index: int):
        if not self.iterations:
            self.iteration_view.clear()
            return
        index = max(0, min(index, len(self.iterations) - 1))
        self.iteration_view.setPlainText(self._format_iteration(index))
        self.counter.setText(f"Шаг {index + 1} из {len(self.iterations)}")

    def show_all(self):
        if not self.iterations:
            return
        chunks = [self._format_iteration(i) for i in range(len(self.iterations))]
        self.iteration_view.setPlainText("\n\n" + ("\n" + "#" * 80 + "\n\n").join(chunks))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Максимальная пропускная способность сети — симплекс-метод")
        self.resize(1380, 900)
        self.model = NetworkModel()
        self.solution: NetworkSolution | None = None
        self.current_path: str | None = None
        self.undo_stack: list[dict] = []
        self.redo_stack: list[dict] = []
        self._restoring = False

        self.scene = NetworkScene(self)
        self.scene.on_node_moved = self._node_moved
        self.scene.on_double_click = self._graphics_double_click
        self.view = ZoomGraphicsView(self.scene)
        self.tabs = QTabWidget()
        editor = QWidget()
        editor_layout = QVBoxLayout(editor)
        hint = QLabel(
            "Добавляйте узлы и ориентированные линии, задавайте пропускные способности. "
            "Перетаскивайте узлы мышью; колёсико масштабирует поле, перетаскивание пустого места перемещает его."
        )
        hint.setWordWrap(True)
        editor_layout.addWidget(hint)
        editor_layout.addWidget(self.view)
        self.results_tab = ResultsTab()
        self.solution_tab = SolutionTab()
        self.tabs.addTab(editor, "Редактор сети")
        self.tabs.addTab(self.results_tab, "Результаты")
        self.tabs.addTab(self.solution_tab, "Ход решения")
        self.setCentralWidget(self.tabs)
        self._create_actions()
        self._update_scene()
        self.statusBar().showMessage("Готово. Создайте сеть и назначьте источник и сток.")

    def _create_actions(self):
        toolbar = QToolBar("Основные действия", self)
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        actions = [
            ("Новый", self.new_project),
            ("Открыть", self.open_project),
            ("Сохранить", self.save_project),
            ("Добавить узел", self.add_node),
            ("Добавить линию", self.add_edge),
            ("Изменить", self.edit_selected),
            ("Удалить", self.delete_selected),
            ("Источник", self.set_source),
            ("Сток", self.set_sink),
            ("Отменить", self.undo),
            ("Повторить", self.redo),
            ("Рассчитать", self.calculate),
        ]
        for text, callback in actions:
            action = toolbar.addAction(text)
            action.triggered.connect(callback)
        self.statusBar()

    def _snapshot(self) -> dict:
        return self.model.to_dict()

    def _begin_edit(self):
        if self._restoring:
            return
        self.undo_stack.append(self._snapshot())
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def _invalidate_results(self):
        self.solution = None
        self.results_tab.clear()
        self.solution_tab.clear()
        self._update_scene()
        self.statusBar().showMessage("Сеть изменена: предыдущие результаты расчёта больше не актуальны.")

    def _update_scene(self):
        self.scene.draw_model(self.model, self.solution)

    def _node_moved(self, node_id: str, pos: QPointF):
        try:
            node = self.model.node_by_id(node_id)
        except KeyError:
            return
        node.x = float(pos.x())
        node.y = float(pos.y())
        self.scene.update_connections_for(node_id)

    def _graphics_double_click(self, kind: str, item_id: str):
        if kind == "node":
            self._edit_node(item_id)
        else:
            self._edit_edge(item_id)

    def _selected_node(self) -> str | None:
        for item in self.scene.selectedItems():
            if isinstance(item, NodeGraphicsItem):
                return item.node_id
        return None

    def _selected_edge(self) -> str | None:
        for item in self.scene.selectedItems():
            if isinstance(item, ConnectionGraphicsItem):
                return item.edge_id
        return None

    def add_node(self):
        dialog = NodeDialog(self, default_id=self.model.next_node_id())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        node_id, name = dialog.values()
        if not node_id or not name:
            QMessageBox.warning(self, "Некорректные данные", "Идентификатор и название узла обязательны.")
            return
        if any(node.id == node_id for node in self.model.nodes):
            QMessageBox.warning(self, "Дублирование", f"Узел {node_id} уже существует.")
            return
        center = self.view.mapToScene(self.view.viewport().rect().center())
        self._begin_edit()
        self.model.nodes.append(NetworkNode(node_id, name, center.x(), center.y()))
        self._invalidate_results()

    def add_edge(self):
        if len(self.model.nodes) < 2:
            QMessageBox.information(self, "Недостаточно узлов", "Сначала добавьте не менее двух узлов.")
            return
        dialog = EdgeDialog(self, self.model)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        edge_id, source, target, capacity = dialog.values()
        self._store_edge(edge_id, source, target, capacity, old_id=None)

    def _store_edge(self, edge_id: str, source: str, target: str, capacity: float, old_id: str | None):
        if not edge_id:
            QMessageBox.warning(self, "Некорректные данные", "Идентификатор линии обязателен.")
            return
        if source == target:
            QMessageBox.warning(self, "Некорректное соединение", "Начальный и конечный узлы линии должны различаться.")
            return
        if any(edge.id == edge_id and edge.id != old_id for edge in self.model.edges):
            QMessageBox.warning(self, "Дублирование", f"Линия {edge_id} уже существует.")
            return
        if old_id is not None:
            self._begin_edit()
            index = next(i for i, edge in enumerate(self.model.edges) if edge.id == old_id)
            self.model.edges[index] = NetworkEdge(edge_id, source, target, capacity)
        else:
            self._begin_edit()
            self.model.edges.append(NetworkEdge(edge_id, source, target, capacity))
        self._invalidate_results()

    def _edit_node(self, node_id: str):
        node = self.model.node_by_id(node_id)
        dialog = NodeDialog(self, node=node)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_id, new_name = dialog.values()
        if not new_id or not new_name:
            QMessageBox.warning(self, "Некорректные данные", "Идентификатор и название узла обязательны.")
            return
        if any(other.id == new_id and other.id != node_id for other in self.model.nodes):
            QMessageBox.warning(self, "Дублирование", f"Узел {new_id} уже существует.")
            return
        self._begin_edit()
        node.id = new_id
        node.name = new_name
        if self.model.source_id == node_id:
            self.model.source_id = new_id
        if self.model.sink_id == node_id:
            self.model.sink_id = new_id
        for edge in self.model.edges:
            if edge.source == node_id:
                edge.source = new_id
            if edge.target == node_id:
                edge.target = new_id
        self._invalidate_results()

    def _edit_edge(self, edge_id: str):
        edge = self.model.edge_by_id(edge_id)
        dialog = EdgeDialog(self, self.model, edge=edge)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_id, source, target, capacity = dialog.values()
        self._store_edge(new_id, source, target, capacity, old_id=edge_id)

    def edit_selected(self):
        node_id = self._selected_node()
        edge_id = self._selected_edge()
        if node_id:
            self._edit_node(node_id)
        elif edge_id:
            self._edit_edge(edge_id)
        else:
            QMessageBox.information(self, "Выбор не сделан", "Выберите узел или линию на рабочем поле.")

    def delete_selected(self):
        node_id = self._selected_node()
        edge_id = self._selected_edge()
        if node_id:
            answer = QMessageBox.question(self, "Удаление узла", f"Удалить узел {node_id} и все связанные линии?")
            if answer != QMessageBox.StandardButton.Yes:
                return
            self._begin_edit()
            self.model.nodes = [node for node in self.model.nodes if node.id != node_id]
            self.model.edges = [edge for edge in self.model.edges if edge.source != node_id and edge.target != node_id]
            if self.model.source_id == node_id:
                self.model.source_id = None
            if self.model.sink_id == node_id:
                self.model.sink_id = None
            self._invalidate_results()
        elif edge_id:
            self._begin_edit()
            self.model.edges = [edge for edge in self.model.edges if edge.id != edge_id]
            self._invalidate_results()
        else:
            QMessageBox.information(self, "Выбор не сделан", "Выберите узел или линию для удаления.")

    def set_source(self):
        node_id = self._selected_node()
        if not node_id:
            QMessageBox.information(self, "Выбор не сделан", "Выберите узел, который станет источником.")
            return
        if node_id == self.model.sink_id:
            QMessageBox.warning(self, "Недопустимый выбор", "Источник и сток не могут совпадать.")
            return
        self._begin_edit()
        self.model.source_id = node_id
        self._invalidate_results()

    def set_sink(self):
        node_id = self._selected_node()
        if not node_id:
            QMessageBox.information(self, "Выбор не сделан", "Выберите узел, который станет стоком.")
            return
        if node_id == self.model.source_id:
            QMessageBox.warning(self, "Недопустимый выбор", "Источник и сток не могут совпадать.")
            return
        self._begin_edit()
        self.model.sink_id = node_id
        self._invalidate_results()

    def undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append(self._snapshot())
        snapshot = self.undo_stack.pop()
        self._restore_snapshot(snapshot)

    def redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append(self._snapshot())
        snapshot = self.redo_stack.pop()
        self._restore_snapshot(snapshot)

    def _restore_snapshot(self, snapshot: dict):
        self._restoring = True
        try:
            self.model = NetworkModel.from_dict(snapshot)
        finally:
            self._restoring = False
        self._invalidate_results()

    def new_project(self):
        answer = QMessageBox.question(self, "Новый проект", "Создать новый проект? Несохранённые изменения будут потеряны.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._begin_edit()
        self.model = NetworkModel()
        self.current_path = None
        self._invalidate_results()

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Открыть проект", "", "Проект сети (*.json)")
        if not path:
            return
        try:
            loaded = load_project(path)
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка открытия", str(exc))
            return
        self._begin_edit()
        self.model = loaded
        self.current_path = path
        self._invalidate_results()
        self.statusBar().showMessage(f"Проект загружен: {Path(path).name}")

    def save_project(self):
        path = self.current_path
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "Сохранить проект", "network.json", "Проект сети (*.json)")
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            save_project(self.model, path)
            self.current_path = path
            self.statusBar().showMessage(f"Проект сохранён: {Path(path).name}")
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка сохранения", str(exc))

    def calculate(self):
        errors = self.model.validate()
        if errors:
            QMessageBox.warning(self, "Модель сети некорректна", "\n".join(errors))
            return
        try:
            solution = solve_network(self.model)
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка расчёта", str(exc))
            return
        self.solution = solution
        self.results_tab.show_solution(self.model, solution)
        self.solution_tab.set_solution(self.model, solution)
        self._update_scene()
        self.tabs.setCurrentWidget(self.results_tab)
        self.statusBar().showMessage(f"Расчёт завершён. Максимальный поток: {solution.max_flow:g} Мбит/с")
        if solution.validation_issues:
            QMessageBox.warning(self, "Проверка результата", "\n".join(solution.validation_issues))

    def closeEvent(self, event):
        event.accept()
