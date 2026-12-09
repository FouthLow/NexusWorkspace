import json
import shutil
import uuid
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFileDialog,
    QMessageBox,
    QApplication,
)

from canvas.view import CanvasView
from canvas.items import NodeItem, ConnectionItem
from ui.theme import apply_theme


APP_DIR = Path(__file__).resolve().parents[2]

WORKSPACE_DIR = APP_DIR / ".workspace"
ASSET_DIR = WORKSPACE_DIR / "assets"
SAVE_FILE = WORKSPACE_DIR / "workspace.json"


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        apply_theme(QApplication.instance())

        self.setWindowTitle("Nexus Workspace")
        self.resize(1440, 900)

        self.nodes = {}
        self.connections = []

        self.pending_connection = None

        self._build_ui()
        self._load_workspace()

        self.autosave = QTimer(self)
        self.autosave.setInterval(1800)
        self.autosave.timeout.connect(self.save_workspace)
        self.autosave.start()

        self.view.scene().selectionChanged.connect(
            self._selection_changed
        )

        self.view.connect_click.connect(
            self._connect_click
        )

    # ----------------------------------
    # PATH HELPERS
    # ----------------------------------

    def _to_workspace_path_str(self, raw_path):
        if not raw_path:
            return None

        path = Path(raw_path)
        try:
            rel = path.resolve().relative_to(WORKSPACE_DIR.resolve())
            return rel.as_posix()
        except (ValueError, OSError):
            return str(path)

    def _resolve_workspace_path(self, stored_path):
        if not stored_path:
            return None

        path = Path(stored_path)
        if not path.is_absolute():
            candidate = WORKSPACE_DIR / path
            if candidate.exists():
                return str(candidate.resolve())

        if path.exists():
            return str(path.resolve())

        return None

    # ----------------------------------
    # UI
    # ----------------------------------

    def _build_ui(self):

        central = QWidget()

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # TOP BAR

        top = QWidget()
        top.setObjectName("topbar")

        top.setStyleSheet("""
            #topbar {
                background: #20232b;
                border-bottom: 1px solid #343945;
            }
        """)

        bar = QHBoxLayout(top)
        bar.setContentsMargins(16, 9, 16, 9)

        brand = QLabel("NEXUS")
        brand.setStyleSheet("""
            font-size: 17px;
            font-weight: 800;
            letter-spacing: 2px;
            color: #aab3ff;
        """)

        bar.addWidget(brand)

        subtitle = QLabel(" / VISUAL WORKSPACE")
        subtitle.setStyleSheet("""
            color: #858c9c;
            font-size: 10px;
        """)

        bar.addWidget(subtitle)
        bar.addStretch()

        buttons = [
            ("＋ Note", self.add_note),
            ("</> Code", self.add_code),
            ("▧ Image", self.add_image),
            ("↗ Connect", self.toggle_connect),
            ("Delete", self.delete_selected),
        ]

        for label, callback in buttons:

            button = QPushButton(label)

            button.setCursor(Qt.PointingHandCursor)

            button.clicked.connect(callback)

            button.setStyleSheet("""
                QPushButton {
                    background: #303541;
                    border: 1px solid #414858;
                    border-radius: 7px;
                    padding: 8px 13px;
                    color: #e8eaf0;
                }

                QPushButton:hover {
                    background: #3a4150;
                }
            """)

            bar.addWidget(button)

        root.addWidget(top)

        # CANVAS

        self.view = CanvasView(self)
        self.view.setStyleSheet("border: 0;")

        root.addWidget(self.view, 1)

        # FOOTER

        footer = QWidget()

        footer.setStyleSheet("""
            background: #20232b;
            border-top: 1px solid #343945;
        """)

        foot = QHBoxLayout(footer)
        foot.setContentsMargins(15, 6, 15, 6)

        self.status_label = QLabel(
            "Ready  •  Space + drag to pan  •  Wheel to zoom"
        )

        self.status_label.setStyleSheet("""
            color: #8991a2;
            font-size: 11px;
        """)

        foot.addWidget(self.status_label)
        foot.addStretch()

        self.selection_label = QLabel("0 selected")

        self.selection_label.setStyleSheet("""
            color: #8991a2;
            font-size: 11px;
        """)

        foot.addWidget(self.selection_label)

        root.addWidget(footer)

        self.setCentralWidget(central)

        # SHORTCUT SAVE

        save_action = QAction(self)
        save_action.setShortcut(QKeySequence.Save)
        save_action.triggered.connect(self.save_workspace)

        self.addAction(save_action)

    # ----------------------------------
    # NODE SYSTEM
    # ----------------------------------

    def _new_node(
        self,
        kind,
        title=None,
        body="",
        image_path=None,
        pos=None,
        node_id=None
    ):

        node_id = node_id or uuid.uuid4().hex[:10]

        node = NodeItem(
            node_id,
            kind,
            title,
            body,
            image_path
        )

        self.view.scene().addItem(node)

        if pos is None:

            center = self.view.mapToScene(
                self.view.viewport().rect().center()
            )

            offset = len(self.nodes) * 25

            pos = (
                center.x() - 135 + offset,
                center.y() - 95 + offset
            )

        node.setPos(pos[0], pos[1])

        self.nodes[node_id] = node

        node.title_item.document().contentsChanged.connect(
            self._schedule_save
        )

        node.body_item.document().contentsChanged.connect(
            self._schedule_save
        )

        self._schedule_save()

        return node

    def add_note(self):
        self._new_node("note")

    def add_code(self):
        self._new_node("code")

    def add_image(self):

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Image",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"
        )

        if not path:
            return

        ASSET_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        source = Path(path)

        destination = ASSET_DIR / (
            f"{uuid.uuid4().hex[:8]}_{source.name}"
        )

        try:
            shutil.copy2(source, destination)

        except OSError as error:

            QMessageBox.warning(
                self,
                "Import Failed",
                str(error)
            )

            return

        self._new_node(
            "image",
            title=source.stem,
            image_path=str(destination.resolve())
        )

    # ----------------------------------
    # CONNECTION SYSTEM
    # ----------------------------------

    def toggle_connect(self):

        self.view.connect_mode = (
            not self.view.connect_mode
        )

        self.pending_connection = None

        if self.view.connect_mode:

            self.status_label.setText(
                "Connect mode: select two nodes"
            )

            self.view.viewport().setCursor(
                Qt.CrossCursor
            )

        else:

            self.status_label.setText(
                "Ready  •  Space + drag to pan"
            )

            self.view.viewport().setCursor(
                Qt.ArrowCursor
            )

    def _connect_click(self, node):

        if node is None:
            return

        if self.pending_connection is None:

            self.pending_connection = node

            self.status_label.setText(
                "Source selected — click target node"
            )

            return

        source = self.pending_connection
        target = node

        self.pending_connection = None

        if source is target:
            return

        already_connected = any(
            (
                edge.source is source
                and edge.target is target
            )
            or (
                edge.source is target
                and edge.target is source
            )
            for edge in self.connections
        )

        if already_connected:
            return

        edge = ConnectionItem(source, target)

        self.view.scene().addItem(edge)

        self.connections.append(edge)

        self.status_label.setText(
            "Nodes connected successfully"
        )

        self._schedule_save()

    # ----------------------------------
    # DELETE SYSTEM
    # ----------------------------------

    def delete_selected(self):

        selected = self.view.scene().selectedItems()

        selected_nodes = [
            item
            for item in selected
            if isinstance(item, NodeItem)
        ]

        if not selected_nodes:
            return

        selected_ids = {
            node.node_id
            for node in selected_nodes
        }

        # Remove connected edges first

        for edge in list(self.connections):

            if (
                edge.source.node_id in selected_ids
                or edge.target.node_id in selected_ids
            ):

                if edge in edge.source.edges:
                    edge.source.edges.remove(edge)

                if edge in edge.target.edges:
                    edge.target.edges.remove(edge)

                self.view.scene().removeItem(edge)

                self.connections.remove(edge)

        # Remove nodes

        for node in selected_nodes:

            self.view.scene().removeItem(node)

            self.nodes.pop(
                node.node_id,
                None
            )

        self._schedule_save()

    # ----------------------------------
    # SELECTION
    # ----------------------------------

    def _selection_changed(self):

        count = len([
            item
            for item in self.view.scene().selectedItems()
            if isinstance(item, NodeItem)
        ])

        self.selection_label.setText(
            f"{count} selected"
        )

    # ----------------------------------
    # AUTOSAVE
    # ----------------------------------

    def _schedule_save(self):

        if hasattr(self, "autosave"):
            self.autosave.start()

    def save_workspace(self):

        WORKSPACE_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        nodes_data = []
        for node in self.nodes.values():
            payload = node.to_dict()
            payload["image_path"] = self._to_workspace_path_str(
                payload.get("image_path")
            )
            nodes_data.append(payload)

        data = {
            "version": 2,
            "nodes": nodes_data,
            "connections": [
                edge.to_dict()
                for edge in self.connections
            ],
        }

        temporary_file = SAVE_FILE.with_suffix(".tmp")

        try:

            temporary_file.write_text(
                json.dumps(
                    data,
                    indent=2,
                    ensure_ascii=False
                ),
                encoding="utf-8"
            )

            temporary_file.replace(SAVE_FILE)

            self.status_label.setText(
                "Saved locally  •  .workspace/workspace.json"
            )

        except OSError as error:

            self.status_label.setText(
                f"Save failed: {error}"
            )

    # ----------------------------------
    # LOAD WORKSPACE
    # ----------------------------------


    def _load_workspace(self):
        def create_default_workspace():
            first = self._new_node(
                "note",
                "Welcome to Nexus",
                "Your workspace is ready.\n\n"
                "Create notes, code snippets, and image references.\n\n"
                "Everything is saved locally."
            )

            second = self._new_node(
                "code",
                "Scratchpad",
                "# A small place for code ideas\n\n"
                "print('Hello, Nexus!')"
            )

            first.setPos(-340, -100)
            second.setPos(40, 40)

        if not SAVE_FILE.exists():
            create_default_workspace()
            return

        try:
            data = json.loads(
                SAVE_FILE.read_text(encoding="utf-8")
            )

            if not isinstance(data, dict):
                raise ValueError("Invalid workspace format.")

            saved_nodes = data.get("nodes", [])

            if not isinstance(saved_nodes, list):
                raise ValueError("Invalid nodes data.")

            if not saved_nodes:
                create_default_workspace()
                self.save_workspace()
                return

            for item in saved_nodes:
                if not isinstance(item, dict):
                    continue

                image_path = self._resolve_workspace_path(
                    item.get("image_path")
                )

                self._new_node(
                    kind=item.get("kind", "note"),
                    title=item.get("title"),
                    body=item.get("body", ""),
                    image_path=image_path,
                    pos=(
                        item.get("x", 0),
                        item.get("y", 0)
                    ),
                    node_id=item.get("id")
                )

            for item in data.get("connections", []):
                if not isinstance(item, dict):
                    continue

                source = self.nodes.get(item.get("source"))
                target = self.nodes.get(item.get("target"))

                if source and target:
                    edge = ConnectionItem(source, target)
                    self.view.scene().addItem(edge)
                    self.connections.append(edge)

        except (OSError, json.JSONDecodeError, ValueError) as error:
            QMessageBox.warning(
                self,
                "Workspace Load Error",
                "Could not load the previous workspace.\n\n"
                f"{error}"
            )


    # ----------------------------------
    # CLOSE
    # ----------------------------------

    def closeEvent(self, event):

        self.save_workspace()

        event.accept()