
import json
import shutil
import uuid
from pathlib import Path
from datetime import datetime, timezone

from PySide6.QtCore import Qt, QTimer, QDir, QSettings, QUrl
from PySide6.QtGui import QAction, QKeySequence, QDesktopServices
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
    QTreeView,
    QFileSystemModel,
    QSplitter,
    QMenu,
    QInputDialog,
    QAbstractItemView,
)

from canvas.view import CanvasView
from canvas.items import NodeItem, ConnectionItem
from ui.theme import apply_theme


APP_DIR = Path(__file__).resolve().parents[2]
LEGACY_SAVE_FILE = APP_DIR / ".workspace" / "workspace.json"

PROJECT_METADATA_DIR = ".nexus"
PROJECT_METADATA_FILE = "project.json"
PROJECT_ASSET_DIR = "assets"

DOCUMENT_EXTENSION = ".ns"


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        apply_theme(QApplication.instance())

        self.setWindowTitle("Nexus Workspace")
        self.resize(1440, 900)

        self.settings = QSettings(
            "NexusWorkspace",
            "NexusWorkspace"
        )

        self.project_root = None
        self.document_path = None

        self.nodes = {}
        self.connections = []
        self.pending_connection = None

        self.loading_document = False

        self._setup_explorer()
        self._build_ui()

        self.autosave = QTimer(self)
        self.autosave.setInterval(1800)
        self.autosave.timeout.connect(self.save_workspace)

        self.view.scene().selectionChanged.connect(
            self._selection_changed
        )

        self.view.connect_click.connect(
            self._connect_click
        )

        self.autosave.start()

        self._restore_last_project()

    # ==================================================
    # PROJECT SYSTEM
    # ==================================================

    def _project_metadata_path(self, root=None):
        root = root or self.project_root

        if root is None:
            return None

        return (
            root
            / PROJECT_METADATA_DIR
            / PROJECT_METADATA_FILE
        )

    def _initialize_project(self, root):
        root = Path(root).resolve()

        metadata_dir = root / PROJECT_METADATA_DIR
        metadata_file = metadata_dir / PROJECT_METADATA_FILE

        try:
            metadata_dir.mkdir(
                parents=True,
                exist_ok=True
            )

            if not metadata_file.exists():
                metadata = {
                    "name": root.name,
                    "version": 1,
                    "created": datetime.now(
                        timezone.utc
                    ).isoformat(),
                    "application": "Nexus Workspace"
                }

                metadata_file.write_text(
                    json.dumps(
                        metadata,
                        indent=2,
                        ensure_ascii=False
                    ),
                    encoding="utf-8"
                )

            else:
                metadata = json.loads(
                    metadata_file.read_text(
                        encoding="utf-8"
                    )
                )

                if not isinstance(metadata, dict):
                    raise ValueError(
                        "Invalid project metadata."
                    )

        except (OSError, json.JSONDecodeError, ValueError) as error:
            QMessageBox.warning(
                self,
                "Project Initialization Failed",
                str(error)
            )
            return False

        return True

    def _restore_last_project(self):
        last_project = self.settings.value(
            "last_project",
            ""
        )

        if not last_project:
            self.status_label.setText(
                "Open a project to get started"
            )
            return

        path = Path(last_project)

        if path.is_dir():
            self.open_project(path)

    def create_project(self):
        parent = QFileDialog.getExistingDirectory(
            self,
            "Choose Project Location",
            str(Path.home())
        )

        if not parent:
            return

        name, accepted = QInputDialog.getText(
            self,
            "New Project",
            "Project name:"
        )

        if not accepted or not name.strip():
            return

        name = name.strip()

        if (
            Path(name).name != name
            or name in (".", "..")
        ):
            QMessageBox.warning(
                self,
                "Invalid Project Name",
                "Please enter a valid project name."
            )
            return

        project_path = Path(parent) / name

        if project_path.exists():
            QMessageBox.warning(
                self,
                "Project Already Exists",
                "A folder with that name already exists."
            )
            return

        try:
            project_path.mkdir(parents=True)

        except OSError as error:
            QMessageBox.warning(
                self,
                "Create Project Failed",
                str(error)
            )
            return

        if not self.open_project(project_path):
            return

        self.create_canvas(
            target_folder=project_path,
            default_name="Welcome"
        )

    def open_project(self, root):
        root = Path(root).resolve()

        if not root.is_dir():
            return False

        if self.project_root == root:
            return True

        if not self._initialize_project(root):
            return False

        # Simpan dokumen sebelumnya sebelum berpindah project.
        self.save_workspace()

        self._clear_canvas()

        self.project_root = root
        self.document_path = None

        self.settings.setValue(
            "last_project",
            str(root)
        )

        self.setWindowTitle(
            f"{root.name} - Nexus Workspace"
        )

        self.explorer_model.setRootPath(str(root))

        self.explorer.setRootIndex(
            self.explorer_model.index(str(root))
        )

        self.explorer.expandToDepth(0)

        self.project_name_label.setText(root.name)

        # Buka dokumen .ns pertama di root project.
        documents = sorted(
            root.glob(f"*{DOCUMENT_EXTENSION}"),
            key=lambda item: item.name.lower()
        )

        if documents:
            self._load_document(documents[0])

        else:
            self.create_canvas(
                target_folder=root,
                default_name="Welcome"
            )

        self.status_label.setText(
            f"Project opened  •  {root.name}"
        )

        return True

    def choose_project(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "Open Project Folder",
            str(self.project_root or Path.home())
        )

        if folder:
            self.open_project(folder)

    # ==================================================
    # DOCUMENT SYSTEM
    # ==================================================

    def _serialize_document(self):
        nodes_data = []

        for node in self.nodes.values():
            payload = node.to_dict()

            image_path = payload.get("image_path")

            if image_path and self.project_root:
                image = Path(image_path).resolve()

                try:
                    payload["image_path"] = (
                        image.relative_to(
                            self.project_root
                        ).as_posix()
                    )

                except ValueError:
                    payload["image_path"] = str(image)

            nodes_data.append(payload)

        return {
            "version": 1,
            "application": "Nexus Workspace",
            "nodes": nodes_data,
            "connections": [
                edge.to_dict()
                for edge in self.connections
            ],
        }

    def save_workspace(self):
        if (
            self.document_path is None
            or self.loading_document
        ):
            return False

        try:
            self.document_path.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            data = self._serialize_document()

            temporary_file = self.document_path.with_name(
                self.document_path.name + ".tmp"
            )

            temporary_file.write_text(
                json.dumps(
                    data,
                    indent=2,
                    ensure_ascii=False
                ),
                encoding="utf-8"
            )

            temporary_file.replace(
                self.document_path
            )

            self.status_label.setText(
                f"Saved  •  {self.document_path.name}"
            )

            return True

        except (OSError, TypeError, ValueError) as error:
            self.status_label.setText(
                f"Save failed: {error}"
            )
            return False

    def _clear_canvas(self):
        self.view.scene().clear()

        self.nodes.clear()
        self.connections.clear()

        self.pending_connection = None

    def _resolve_image_path(self, stored_path):
        if not stored_path:
            return None

        path = Path(stored_path)

        if path.is_absolute():
            return str(path) if path.exists() else None

        if self.project_root:
            candidate = self.project_root / path

            if candidate.exists():
                return str(candidate.resolve())

        # Kompatibilitas dengan workspace lama.
        legacy_candidate = (
            APP_DIR / ".workspace" / path
        )

        if legacy_candidate.exists():
            return str(legacy_candidate.resolve())

        return None

    def _load_document(self, path):
        path = Path(path).resolve()

        if path.suffix.lower() != DOCUMENT_EXTENSION:
            return False

        if not path.is_file():
            return False

        if self.document_path == path:
            return True

        try:
            data = json.loads(
                path.read_text(encoding="utf-8")
            )

            if not isinstance(data, dict):
                raise ValueError(
                    "Invalid document format."
                )

            saved_nodes = data.get("nodes", [])
            saved_connections = data.get(
                "connections",
                []
            )

            if not isinstance(saved_nodes, list):
                raise ValueError("Invalid nodes data.")

            if not isinstance(saved_connections, list):
                raise ValueError(
                    "Invalid connections data."
                )

        except (OSError, json.JSONDecodeError, ValueError) as error:
            QMessageBox.warning(
                self,
                "Document Load Error",
                str(error)
            )
            return False

        # Simpan dokumen yang sedang aktif.
        if self.document_path is not None:
            if not self.save_workspace():
                answer = QMessageBox.question(
                    self,
                    "Save Failed",
                    "The current document could not be saved.\n"
                    "Continue opening another document?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No
                )

                if answer != QMessageBox.Yes:
                    return False

        self.loading_document = True

        try:
            self._clear_canvas()

            for item in saved_nodes:
                if not isinstance(item, dict):
                    continue

                image_path = self._resolve_image_path(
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

            for item in saved_connections:
                if not isinstance(item, dict):
                    continue

                source = self.nodes.get(
                    item.get("source")
                )

                target = self.nodes.get(
                    item.get("target")
                )

                if source and target:
                    edge = ConnectionItem(
                        source,
                        target
                    )

                    self.view.scene().addItem(edge)
                    self.connections.append(edge)

            self.document_path = path

        except Exception as error:
            self._clear_canvas()

            self.loading_document = False

            QMessageBox.warning(
                self,
                "Document Error",
                str(error)
            )

            return False

        self.loading_document = False

        self.setWindowTitle(
            f"{path.name} - {self.project_root.name} - Nexus Workspace"
        )

        self.status_label.setText(
            f"Opened  •  {path.name}"
        )

        return True

    def create_canvas(
        self,
        target_folder=None,
        default_name=None
    ):
        if self.project_root is None:
            QMessageBox.information(
                self,
                "No Project",
                "Open or create a project first."
            )
            return

        folder = Path(
            target_folder or self.project_root
        )

        if default_name is None:
            name, accepted = QInputDialog.getText(
                self,
                "New Canvas",
                "Canvas name:"
            )

            if not accepted or not name.strip():
                return

            name = name.strip()

        else:
            name = default_name

        if Path(name).name != name or name in (".", ".."):
            QMessageBox.warning(
                self,
                "Invalid Name",
                "Please enter a valid canvas name."
            )
            return

        if not name.lower().endswith(DOCUMENT_EXTENSION):
            name += DOCUMENT_EXTENSION

        target = folder / name

        if target.exists():
            QMessageBox.warning(
                self,
                "File Already Exists",
                "A file with that name already exists."
            )
            return

        if self.document_path is not None:
            if not self.save_workspace():
                return

        try:
            target.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "application": "Nexus Workspace",
                        "nodes": [],
                        "connections": []
                    },
                    indent=2,
                    ensure_ascii=False
                ),
                encoding="utf-8"
            )

        except OSError as error:
            QMessageBox.warning(
                self,
                "Create Canvas Failed",
                str(error)
            )
            return

        self._load_document(target)
        self.refresh_explorer()

    # ==================================================
    # EXPLORER
    # ==================================================

    def _setup_explorer(self):
        self.explorer_model = QFileSystemModel(self)

        self.explorer_model.setFilter(
            QDir.AllEntries | QDir.NoDotAndDotDot
        )

        self.explorer_model.setReadOnly(False)

        self.explorer_model.setRootPath("")

    def refresh_explorer(self):
        if self.project_root is None:
            return

        self.explorer_model.setRootPath(
            str(self.project_root)
        )

        self.explorer.setRootIndex(
            self.explorer_model.index(
                str(self.project_root)
            )
        )

    def create_folder(self, target_folder=None):
        if self.project_root is None:
            return

        folder = Path(
            target_folder or self.project_root
        )

        name, accepted = QInputDialog.getText(
            self,
            "New Folder",
            "Folder name:"
        )

        if not accepted or not name.strip():
            return

        name = name.strip()

        if Path(name).name != name or name in (".", ".."):
            QMessageBox.warning(
                self,
                "Invalid Name",
                "Please enter a valid folder name."
            )
            return

        try:
            (folder / name).mkdir()
            self.refresh_explorer()

        except OSError as error:
            QMessageBox.warning(
                self,
                "Create Folder Failed",
                str(error)
            )

    def create_file(self, target_folder=None):
        if self.project_root is None:
            return

        folder = Path(
            target_folder or self.project_root
        )

        name, accepted = QInputDialog.getText(
            self,
            "New File",
            "File name:"
        )

        if not accepted or not name.strip():
            return

        name = name.strip()

        if Path(name).name != name or name in (".", ".."):
            QMessageBox.warning(
                self,
                "Invalid Name",
                "Please enter a valid file name."
            )
            return

        target = folder / name

        if target.exists():
            QMessageBox.warning(
                self,
                "File Already Exists",
                "A file with that name already exists."
            )
            return

        try:
            if target.suffix.lower() == DOCUMENT_EXTENSION:
                target.write_text(
                    json.dumps(
                        {
                            "version": 1,
                            "application": "Nexus Workspace",
                            "nodes": [],
                            "connections": []
                        },
                        indent=2
                    ),
                    encoding="utf-8"
                )
            else:
                target.touch()

        except OSError as error:
            QMessageBox.warning(
                self,
                "Create File Failed",
                str(error)
            )
            return

        self.refresh_explorer()

        if target.suffix.lower() == DOCUMENT_EXTENSION:
            self._load_document(target)

    def _explorer_path(self, index):
        if not index.isValid():
            return None

        return Path(
            self.explorer_model.filePath(index)
        )

    def _explorer_double_clicked(self, index):
        path = self._explorer_path(index)

        if path is None or not path.is_file():
            return

        if path.suffix.lower() == DOCUMENT_EXTENSION:
            self._load_document(path)

        else:
            QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(path))
            )

    def _explorer_context_menu(self, position):
        index = self.explorer.indexAt(position)

        if index.isValid():
            path = self._explorer_path(index)
        else:
            path = self.project_root

        if path is None:
            return

        if path.is_file():
            target_folder = path.parent
        else:
            target_folder = path

        menu = QMenu(self)

        new_canvas_action = menu.addAction(
            "New Canvas"
        )

        new_file_action = menu.addAction(
            "New File"
        )

        new_folder_action = menu.addAction(
            "New Folder"
        )

        menu.addSeparator()

        open_action = None

        if path.is_file():
            open_action = menu.addAction(
                "Open"
            )

        rename_action = menu.addAction(
            "Rename"
        )

        delete_action = menu.addAction(
            "Delete"
        )

        selected = menu.exec(
            self.explorer.viewport().mapToGlobal(
                position
            )
        )

        if selected == new_canvas_action:
            self.create_canvas(target_folder)

        elif selected == new_file_action:
            self.create_file(target_folder)

        elif selected == new_folder_action:
            self.create_folder(target_folder)

        elif selected == open_action and path.is_file():
            if path.suffix.lower() == DOCUMENT_EXTENSION:
                self._load_document(path)
            else:
                QDesktopServices.openUrl(
                    QUrl.fromLocalFile(str(path))
                )

        elif selected == rename_action:
            self._rename_path(path)

        elif selected == delete_action:
            self._delete_path(path)

    def _rename_path(self, path):
        new_name, accepted = QInputDialog.getText(
            self,
            "Rename",
            "New name:",
            text=path.name
        )

        if not accepted or not new_name.strip():
            return

        new_name = new_name.strip()

        if Path(new_name).name != new_name or new_name in (".", ".."):
            QMessageBox.warning(
                self,
                "Invalid Name",
                "Please enter a valid name."
            )
            return

        target = path.with_name(new_name)

        if target.exists():
            QMessageBox.warning(
                self,
                "Rename Failed",
                "A file or folder with that name already exists."
            )
            return

        if self.document_path is not None:
            try:
                if (
                    path.resolve() == self.document_path
                    or path.resolve() in self.document_path.parents
                ):
                    if not self.save_workspace():
                        return
            except OSError:
                pass

        try:
            old_document = self.document_path

            path.rename(target)

            if old_document is not None:
                try:
                    relative = old_document.relative_to(path)
                    self.document_path = target / relative

                except ValueError:
                    if old_document == path:
                        self.document_path = target

            if self.document_path is not None:
                self.document_path = self.document_path.resolve()

                self.setWindowTitle(
                    f"{self.document_path.name} - "
                    f"{self.project_root.name} - Nexus Workspace"
                )

            self.refresh_explorer()

        except OSError as error:
            QMessageBox.warning(
                self,
                "Rename Failed",
                str(error)
            )

    def _delete_path(self, path):
        if self.project_root is None:
            return

        path = path.resolve()

        if path == self.project_root:
            QMessageBox.warning(
                self,
                "Cannot Delete",
                "The project root cannot be deleted from Explorer."
            )
            return

        if self.document_path is not None:
            active = self.document_path.resolve()

            if active == path or path in active.parents:
                QMessageBox.warning(
                    self,
                    "Cannot Delete",
                    "The active document or its parent folder "
                    "cannot be deleted."
                )
                return

        answer = QMessageBox.question(
            self,
            "Delete",
            f"Delete '{path.name}' permanently?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()

            self.refresh_explorer()

        except OSError as error:
            QMessageBox.warning(
                self,
                "Delete Failed",
                str(error)
            )

    # ==================================================
    # UI
    # ==================================================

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
        bar.setContentsMargins(14, 8, 14, 8)

        brand = QLabel("NEXUS")
        brand.setStyleSheet("""
            font-size: 17px;
            font-weight: 800;
            letter-spacing: 2px;
            color: #aab3ff;
        """)

        bar.addWidget(brand)

        self.project_name_label = QLabel(
            "No Project"
        )

        self.project_name_label.setStyleSheet("""
            color: #858c9c;
            font-size: 11px;
        """)

        bar.addWidget(self.project_name_label)
        bar.addStretch()

        buttons = [
            ("New Project", self.create_project),
            ("Open Project", self.choose_project),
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
                    padding: 7px 10px;
                    color: #e8eaf0;
                }

                QPushButton:hover {
                    background: #3a4150;
                }
            """)

            bar.addWidget(button)

        root.addWidget(top)

        # SPLITTER

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(1)

        # EXPLORER

        sidebar = QWidget()
        sidebar.setMinimumWidth(190)
        sidebar.setMaximumWidth(420)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)

        header = QWidget()
        header.setStyleSheet("""
            background: #20232b;
            border-bottom: 1px solid #343945;
        """)

        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 9, 8, 9)

        explorer_title = QLabel("EXPLORER")
        explorer_title.setStyleSheet("""
            color: #aeb5c5;
            font-size: 11px;
            font-weight: bold;
            letter-spacing: 1px;
        """)

        header_layout.addWidget(explorer_title)
        header_layout.addStretch()

        self.new_canvas_button = self._small_button("＋")
        self.new_canvas_button.setToolTip("New Canvas")
        self.new_canvas_button.clicked.connect(
            lambda: self.create_canvas()
        )

        self.new_file_button = self._small_button("▤")
        self.new_file_button.setToolTip("New File")
        self.new_file_button.clicked.connect(
            lambda: self.create_file()
        )

        self.new_folder_button = self._small_button("▰")
        self.new_folder_button.setToolTip("New Folder")
        self.new_folder_button.clicked.connect(
            lambda: self.create_folder()
        )

        self.refresh_button = self._small_button("⟳")
        self.refresh_button.setToolTip("Refresh")
        self.refresh_button.clicked.connect(
            self.refresh_explorer
        )

        for button in (
            self.new_canvas_button,
            self.new_file_button,
            self.new_folder_button,
            self.refresh_button
        ):
            header_layout.addWidget(button)

        sidebar_layout.addWidget(header)

        self.explorer = QTreeView()
        self.explorer.setModel(self.explorer_model)

        self.explorer.setHeaderHidden(True)
        self.explorer.hideColumn(1)
        self.explorer.hideColumn(2)
        self.explorer.hideColumn(3)

        self.explorer.setAnimated(True)
        self.explorer.setIndentation(16)
        self.explorer.setSortingEnabled(True)
        self.explorer.sortByColumn(0, Qt.AscendingOrder)

        self.explorer.setEditTriggers(
            QTreeView.NoEditTriggers
        )

        self.explorer.setContextMenuPolicy(
            Qt.CustomContextMenu
        )

        self.explorer.customContextMenuRequested.connect(
            self._explorer_context_menu
        )

        self.explorer.doubleClicked.connect(
            self._explorer_double_clicked
        )

        self.explorer.setStyleSheet("""
            QTreeView {
                background: #1b1e25;
                border: none;
                color: #d7dbe5;
                font-size: 12px;
                outline: none;
                padding: 5px;
            }

            QTreeView::item {
                height: 27px;
                padding-left: 3px;
            }

            QTreeView::item:hover {
                background: #292e39;
            }

            QTreeView::item:selected {
                background: #343b55;
                color: white;
            }
        """)

        self.explorer.setDragEnabled(True)
        self.explorer.setAcceptDrops(True)
        self.explorer.setDropIndicatorShown(True)

        self.explorer.setDragDropMode(
            QAbstractItemView.InternalMove
        )

        self.explorer.setDefaultDropAction(Qt.MoveAction)
        
        sidebar_layout.addWidget(
            self.explorer,
            1
        )

        self.splitter.addWidget(sidebar)

        # CANVAS

        self.view = CanvasView(self)
        self.view.setStyleSheet("border: 0;")

        self.splitter.addWidget(self.view)
        self.splitter.setSizes([260, 1180])

        root.addWidget(self.splitter, 1)

        # FOOTER

        footer = QWidget()
        footer.setStyleSheet("""
            background: #20232b;
            border-top: 1px solid #343945;
        """)

        foot = QHBoxLayout(footer)
        foot.setContentsMargins(15, 6, 15, 6)

        self.status_label = QLabel("Ready")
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

        save_action = QAction(self)
        save_action.setShortcut(QKeySequence.Save)
        save_action.triggered.connect(
            self.save_workspace
        )

        self.addAction(save_action)

    def _small_button(self, text):
        button = QPushButton(text)
        button.setFixedSize(25, 25)
        button.setCursor(Qt.PointingHandCursor)

        button.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 4px;
                color: #aeb5c5;
                font-size: 15px;
            }

            QPushButton:hover {
                background: #343945;
                color: white;
            }
        """)

        return button

    # ==================================================
    # NODE SYSTEM
    # ==================================================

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
        if self.document_path is None:
            QMessageBox.information(
                self,
                "No Canvas",
                "Create or open a canvas first."
            )
            return

        self._new_node("note")

    def add_code(self):
        if self.document_path is None:
            QMessageBox.information(
                self,
                "No Canvas",
                "Create or open a canvas first."
            )
            return

        self._new_node("code")

    def add_image(self):
        if self.document_path is None or self.project_root is None:
            QMessageBox.information(
                self,
                "No Canvas",
                "Open a project and canvas first."
            )
            return

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Image",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"
        )

        if not path:
            return

        asset_dir = (
            self.project_root
            / PROJECT_METADATA_DIR
            / PROJECT_ASSET_DIR
        )

        try:
            asset_dir.mkdir(
                parents=True,
                exist_ok=True
            )

            source = Path(path)

            destination = asset_dir / (
                f"{uuid.uuid4().hex[:8]}_{source.name}"
            )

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

    # ==================================================
    # CONNECTION SYSTEM
    # ==================================================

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
            self.status_label.setText("Ready")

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

    # ==================================================
    # DELETE NODE
    # ==================================================

    def delete_selected(self):
        selected = self.view.scene().selectedItems()

        selected_nodes = [
            item for item in selected
            if isinstance(item, NodeItem)
        ]

        if not selected_nodes:
            return

        selected_ids = {
            node.node_id for node in selected_nodes
        }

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

        for node in selected_nodes:
            self.view.scene().removeItem(node)
            self.nodes.pop(node.node_id, None)

        self._schedule_save()

    # ==================================================
    # SELECTION & AUTOSAVE
    # ==================================================

    def _selection_changed(self):
        count = len([
            item for item in self.view.scene().selectedItems()
            if isinstance(item, NodeItem)
        ])

        self.selection_label.setText(
            f"{count} selected"
        )

    def _schedule_save(self):
        if (
            hasattr(self, "autosave")
            and not self.loading_document
            and self.document_path is not None
        ):
            self.autosave.start()

    # ==================================================
    # CLOSE
    # ==================================================

    def closeEvent(self, event):
        self.save_workspace()
        event.accept()
