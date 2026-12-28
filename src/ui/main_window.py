"""Main window module for Nexus Workspace.

Provides the project-aware infinite node canvas, collapsible file explorer,
undo/redo snapshot history, command palette, export tools, and user settings
integration.
"""

import inspect
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import (
    QDir,
    QEasingCurve,
    QEvent,
    QFileInfo,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QRectF,
    QSettings,
    QSize,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QDesktopServices,
    QFont,
    QImage,
    QKeySequence,
    QPainter,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFileDialog,
    QFileIconProvider,
    QFileSystemModel,
    QFrame,
    QGraphicsTextItem,
    QGraphicsView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from canvas.items import ConnectionItem, NodeItem
from canvas.view import CanvasView
from ui.icons import get_icon
from ui.settings_dialog import SettingsDialog
from ui.theme import DEFAULT_SETTINGS, apply_theme, get_theme_palette, load_custom_font

APP_DIR = Path(__file__).resolve().parents[2]
LEGACY_SAVE_FILE = APP_DIR / ".workspace" / "workspace.json"

PROJECT_METADATA_DIR = ".nexus"
PROJECT_METADATA_FILE = "project.json"
PROJECT_ASSET_DIR = "assets"

DOCUMENT_EXTENSION = ".ns"
DEFAULT_CANVAS_NAME = f"Untitled Canvas{DOCUMENT_EXTENSION}"
DEFAULT_FOLDER_NAME = "New Folder"
DEFAULT_FILE_NAME = "New File.txt"

SIDEBAR_DEFAULT_W = 248
SIDEBAR_MIN_W = 180
SIDEBAR_MAX_W = 420
MAX_UNDO_STEPS = 40

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css",
    ".php", ".rs", ".cpp", ".c", ".h", ".cs", ".gd", ".json",
    ".xml", ".yaml", ".yml", ".sql", ".sh", ".bat", ".toml",
}
NOTE_EXTENSIONS = {".txt", ".md"}

_CONN_PARAMS = inspect.signature(ConnectionItem.__init__).parameters
_SUPPORTS_PORTS = "source_port" in _CONN_PARAMS and "target_port" in _CONN_PARAMS


class NexusIconProvider(QFileIconProvider):
    """Custom monochrome SVG icons for Explorer folders and files."""

    def __init__(self):
        super().__init__()
        self._cache = {}

    def _cached(self, key, icon_name, color, size=16):
        if key not in self._cache:
            self._cache[key] = get_icon(
                icon_name, color=color, active_color="#ffffff", size=size
            )
        return self._cache[key]

    def icon(self, arg):
        """Return a cached SVG icon based on file type or folder flag."""
        if isinstance(arg, QFileInfo):
            if arg.isDir():
                return self._cached("dir", "folder", "#8f94ab")
            ext = f".{arg.suffix().lower()}" if arg.suffix() else ""
            if ext == DOCUMENT_EXTENSION:
                return self._cached("canvas", "note", "#e6e7f0")
            if ext in IMAGE_EXTENSIONS:
                return self._cached("img", "image", "#b598d6")
            if ext in CODE_EXTENSIONS:
                return self._cached("code", "code", "#7ea6e0")
            if ext in NOTE_EXTENSIONS:
                return self._cached("note", "note", "#b8bac8")
            return self._cached("file", "file", "#7d8196")
        if arg == QFileIconProvider.Folder:
            return self._cached("dir", "folder", "#8f94ab")
        return self._cached("file", "file", "#7d8196")


class CommandPaletteDialog(QDialog):
    """Quick search & command palette (Ctrl+K) for nodes, canvases, and actions."""

    def __init__(self, entries, parent=None):
        super().__init__(parent)
        self.setObjectName("commandPalette")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True)
        self.setFixedWidth(520)

        self._all_entries = entries
        self._selected_callback = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        search_row = QHBoxLayout()
        search_row.setContentsMargins(6, 2, 6, 2)
        search_row.setSpacing(8)

        icon_label = QLabel()
        icon_label.setPixmap(
            get_icon("search", color="#8c90a6", active_color="#8c90a6", size=16).pixmap(16, 16)
        )
        search_row.addWidget(icon_label)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("paletteInput")
        self.search_input.setPlaceholderText("Search nodes, canvases, or run a command...")
        self.search_input.textChanged.connect(self._filter_entries)
        self.search_input.installEventFilter(self)
        search_row.addWidget(self.search_input, 1)

        layout.addLayout(search_row)

        self.result_list = QListWidget()
        self.result_list.setObjectName("paletteList")
        self.result_list.setIconSize(QSize(15, 15))
        self.result_list.setMaximumHeight(310)
        self.result_list.itemActivated.connect(self._accept_item)
        self.result_list.itemClicked.connect(self._accept_item)
        layout.addWidget(self.result_list)

        hint = QLabel("↑↓ Navigate   •   Enter Select   •   Esc Close")
        hint.setObjectName("paletteHint")
        layout.addWidget(hint)

        self._filter_entries("")

        if parent is not None:
            pg = parent.frameGeometry()
            self.adjustSize()
            self.move(
                pg.center().x() - self.width() // 2,
                pg.top() + 110,
            )

    def eventFilter(self, obj, event):
        """Allow arrow keys and Enter to control the result list from the input."""
        if obj is self.search_input and event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Down, Qt.Key_Up):
                count = self.result_list.count()
                if count > 0:
                    row = self.result_list.currentRow()
                    row = (row + 1) % count if key == Qt.Key_Down else (row - 1) % count
                    self.result_list.setCurrentRow(row)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                current = self.result_list.currentItem()
                if current is not None:
                    self._accept_item(current)
                return True
        return super().eventFilter(obj, event)

    def _filter_entries(self, text):
        query = text.strip().lower()
        self.result_list.clear()

        for entry in self._all_entries:
            label = entry["label"]
            category = entry["category"]
            keywords = entry.get("keywords", "")
            haystack = f"{label} {category} {keywords}".lower()
            if query and query not in haystack:
                continue

            item = QListWidgetItem(f"{label}    —  {category}")
            icon_name = entry.get("icon", "search")
            icon_color = entry.get("color", "#9da2b8")
            item.setIcon(
                get_icon(icon_name, color=icon_color, active_color="#ffffff", size=15)
            )
            item.setData(Qt.UserRole, entry["callback"])
            self.result_list.addItem(item)

        if self.result_list.count() > 0:
            self.result_list.setCurrentRow(0)

    def _accept_item(self, item):
        self._selected_callback = item.data(Qt.UserRole)
        self.accept()

    def run_selected(self):
        """Execute the callback associated with the accepted palette entry."""
        if callable(self._selected_callback):
            self._selected_callback()


class ExplorerTreeView(QTreeView):
    """Tree view with filesystem-aware, conflict-checked drag and drop."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.drop_handler = None

    def dropEvent(self, event):
        """Forward local file drops to the assigned conflict-aware drop handler."""
        if self.drop_handler is None:
            event.ignore()
            return

        mime = event.mimeData()
        urls = mime.urls() if mime.hasUrls() else []
        source_paths = [
            Path(url.toLocalFile()) for url in urls if url.isLocalFile()
        ]

        if not source_paths:
            event.ignore()
            return

        target_index = self.indexAt(event.position().toPoint())
        target_path = (
            Path(self.model().filePath(target_index))
            if target_index.isValid()
            else None
        )

        if self.drop_handler(source_paths, target_path):
            event.setDropAction(Qt.MoveAction)
            event.accept()
        else:
            event.ignore()


class MainWindow(QMainWindow):
    """Primary application window hosting the navigator sidebar and node canvas."""

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Nexus Workspace")
        self.resize(1440, 900)

        self.settings = QSettings("NexusWorkspace", "NexusWorkspace")
        self._autosave_enabled = True
        self._load_and_apply_preferences()

        # Global shortcut to open Settings dialog
        QShortcut(QKeySequence("Ctrl+,"), self, activated=self.open_settings)

        self.project_root = None
        self.document_path = None

        self.nodes = {}
        self.connections = []
        self.pending_connection = None
        self.loading_document = False

        # Undo / redo snapshot state
        self._undo_stack = []
        self._redo_stack = []
        self._last_saved_snapshot = None

        # Sidebar animation state
        self._sidebar_open = True
        self._sidebar_last_width = int(
            self.settings.value("sidebar_width", SIDEBAR_DEFAULT_W)
        )
        self._sidebar_last_width = max(
            SIDEBAR_MIN_W, min(SIDEBAR_MAX_W, self._sidebar_last_width)
        )
        self._sidebar_anim = None

        # Active canvas tool: "select" | "pan" | "connect"
        self._active_tool = "select"

        self._setup_explorer()
        self._build_ui()

        prefs = self._load_preferences()
        self._autosave_enabled = bool(prefs.get("autosave_enabled", True))
        self.autosave = QTimer(self)
        self.autosave.setSingleShot(True)
        self.autosave.setInterval(int(prefs.get("autosave_interval", 1500)))
        self.autosave.timeout.connect(self.save_workspace)

        # Re-apply preferences after CanvasView exists so grid/background sync
        self.apply_preferences(prefs, save=False)

        self.view.scene().selectionChanged.connect(self._selection_changed)
        self.view.connect_click.connect(self._connect_click)
        self.view.files_dropped.connect(self._handle_canvas_drop)

        self._sync_zoom_label()
        self._reposition_overlays()
        self._update_undo_buttons()

        if prefs.get("restore_last_project", True):
            self._restore_last_project()
        else:
            self._set_status("No project open", "saved")

    # ==================================================
    # ICON HELPER
    # ==================================================

    @staticmethod
    def _set_btn_icon(btn, icon_name, color="#c8cbd8", active_color="#ffffff", size=16):
        """Assign a monochrome SVG icon and size to a QPushButton."""
        btn.setIcon(
            get_icon(icon_name, color=color, active_color=active_color, size=size)
        )
        btn.setIconSize(QSize(size, size))

    # ==================================================
    # PROJECT SYSTEM
    # ==================================================

    def _project_metadata_path(self, root=None):
        """Return the path to .nexus/project.json for the given project root."""
        root = root or self.project_root
        if root is None:
            return None
        return root / PROJECT_METADATA_DIR / PROJECT_METADATA_FILE

    def _initialize_project(self, root):
        """Ensure .nexus/project.json exists and is valid JSON."""
        root = Path(root).resolve()
        metadata_dir = root / PROJECT_METADATA_DIR
        metadata_file = metadata_dir / PROJECT_METADATA_FILE

        try:
            metadata_dir.mkdir(parents=True, exist_ok=True)

            if not metadata_file.exists():
                metadata = {
                    "name": root.name,
                    "version": 1,
                    "created": datetime.now(timezone.utc).isoformat(),
                    "application": "Nexus Workspace",
                }
                metadata_file.write_text(
                    json.dumps(metadata, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
            else:
                metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
                if not isinstance(metadata, dict):
                    raise ValueError("Invalid project metadata.")

        except (OSError, json.JSONDecodeError, ValueError) as error:
            QMessageBox.warning(self, "Project Initialization Failed", str(error))
            return False

        return True

    def _restore_last_project(self):
        """Reopen the last used project directory if it still exists."""
        last_project = self.settings.value("last_project", "")
        if not last_project:
            self._set_status("No project open", "saved")
            return

        path = Path(last_project)
        if path.is_dir():
            self.open_project(path)
        else:
            self._set_status("No project open", "saved")

    def create_project(self):
        """Prompt user for a location and name, then create and open a project."""
        parent = QFileDialog.getExistingDirectory(
            self,
            "Choose Project Location",
            str(Path.home()),
        )
        if not parent:
            return

        name, accepted = QInputDialog.getText(
            self,
            "New Project",
            "Project name:",
            text="New Project",
        )
        if not accepted or not name.strip():
            return

        name = self._clean_name(name)
        if not name or Path(name).name != name or name in (".", ".."):
            QMessageBox.warning(
                self,
                "Invalid Project Name",
                "Please enter a valid project name.",
            )
            return

        parent_path = Path(parent).resolve()
        project_path = parent_path / name

        if self._path_exists_ci(parent_path, name):
            suggested = self._unique_name(parent_path, name)
            answer = QMessageBox.question(
                self,
                "Project Already Exists",
                f"A folder named '{name}' already exists.\n\n"
                f"Use '{suggested}' instead?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if answer != QMessageBox.Yes:
                return
            project_path = parent_path / suggested

        try:
            project_path.mkdir(parents=True)
        except OSError as error:
            QMessageBox.warning(self, "Create Project Failed", str(error))
            return

        if not self.open_project(project_path):
            return

        if self.document_path is None:
            self.create_canvas(target_folder=project_path, default_name="Welcome")

    def open_project(self, root):
        """Switch workspace context to the specified project directory."""
        root = Path(root).resolve()
        if not root.is_dir():
            return False

        if self.project_root == root:
            return True

        if not self._initialize_project(root):
            return False

        self.save_workspace()
        self._clear_canvas()
        self._reset_undo_history(set_baseline=False)

        self.project_root = root
        self.document_path = None

        self.settings.setValue("last_project", str(root))
        self.setWindowTitle(f"{root.name} - Nexus Workspace")
        self._update_breadcrumb()

        self.explorer_model.setRootPath(str(root))
        self.explorer.setRootIndex(self.explorer_model.index(str(root)))
        self.explorer.expandToDepth(0)

        documents = sorted(
            root.glob(f"*{DOCUMENT_EXTENSION}"),
            key=lambda item: item.name.lower(),
        )

        if documents:
            self._load_document(documents[0])
        else:
            self.create_canvas(target_folder=root, default_name="Welcome")

        self._set_status("Saved", "saved")
        return True

    def choose_project(self):
        """Open a folder picker dialog to switch projects."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Open Project Folder",
            str(self.project_root or Path.home()),
        )
        if folder:
            self.open_project(folder)

    def _open_project_in_explorer(self):
        if self.project_root is not None and self.project_root.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.project_root)))

    # ==================================================
    # DOCUMENT SYSTEM
    # ==================================================

    def create_canvas(self, target_folder=None, default_name=DEFAULT_CANVAS_NAME):
        """Create a new .ns canvas file inside the project and load it."""
        if self.project_root is None:
            QMessageBox.information(
                self,
                "No Project",
                "Open or create a project first.",
            )
            return None

        folder = self._resolve_target_folder(target_folder)
        if folder is None:
            return None

        base_name = (
            default_name
            if Path(default_name).suffix.lower() == DOCUMENT_EXTENSION
            else f"{default_name}{DOCUMENT_EXTENSION}"
        )

        filename = self._ask_unique_name(
            "New Canvas",
            "Canvas name:",
            folder,
            base_name,
            required_suffix=DOCUMENT_EXTENSION,
        )
        if not filename:
            return None

        canvas_path = folder / filename
        if not self._is_within_project(canvas_path):
            QMessageBox.warning(
                self,
                "Invalid Path",
                "Canvas must stay inside the project folder.",
            )
            return None

        try:
            canvas_path.parent.mkdir(parents=True, exist_ok=True)
            canvas_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "application": "Nexus Workspace",
                        "nodes": [],
                        "connections": [],
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError as error:
            QMessageBox.warning(self, "Create Canvas Failed", str(error))
            return None

        self.refresh_explorer()
        if self._load_document(canvas_path):
            return canvas_path
        return None

    def _serialize_document(self):
        """Convert active nodes and connections into a JSON-serializable dict."""
        nodes_data = []

        for node in self.nodes.values():
            payload = node.to_dict()
            image_path = payload.get("image_path")

            if image_path and self.project_root:
                image = Path(image_path).resolve()
                try:
                    payload["image_path"] = image.relative_to(
                        self.project_root
                    ).as_posix()
                except ValueError:
                    payload["image_path"] = str(image)

            nodes_data.append(payload)

        return {
            "version": 1,
            "application": "Nexus Workspace",
            "nodes": nodes_data,
            "connections": [edge.to_dict() for edge in self.connections],
        }

    def _snapshot_json(self):
        return json.dumps(
            self._serialize_document(), sort_keys=True, ensure_ascii=False
        )

    def save_workspace(self):
        """Persist the active canvas atomically via a temporary file."""
        if self.document_path is None or self.loading_document:
            return False

        try:
            self.document_path.parent.mkdir(parents=True, exist_ok=True)
            data = self._serialize_document()

            temporary_file = self.document_path.with_name(
                f"{self.document_path.name}.tmp"
            )
            temporary_file.write_text(
                json.dumps(data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            temporary_file.replace(self.document_path)

            current_snap = json.dumps(data, sort_keys=True, ensure_ascii=False)
            if (
                self._last_saved_snapshot is not None
                and current_snap != self._last_saved_snapshot
            ):
                self._push_undo_entry(self._last_saved_snapshot)
                self._redo_stack.clear()
            self._last_saved_snapshot = current_snap
            self._update_undo_buttons()

            self._set_status("Saved", "saved")
            return True

        except (OSError, TypeError, ValueError) as error:
            self._set_status(f"Save failed: {error}", "error")
            return False

    def _create_edge(self, source, target, source_port=None, target_port=None):
        """Instantiate and register a ConnectionItem between two nodes."""
        if (
            _SUPPORTS_PORTS
            and source_port is not None
            and target_port is not None
        ):
            edge = ConnectionItem(
                source,
                target,
                source_port=source_port,
                target_port=target_port,
            )
        else:
            edge = ConnectionItem(source, target)
        self.view.scene().addItem(edge)
        self.connections.append(edge)
        return edge

    def _clear_canvas(self):
        """Remove all nodes, edges, and transient connection state from the scene."""
        for edge in list(self.connections):
            if hasattr(edge, "cleanup"):
                edge.cleanup()
        self.view.scene().clear()
        self.nodes.clear()
        self.connections.clear()
        self._exit_connect_mode()
        self._selection_changed()

    def _resolve_image_path(self, stored_path):
        """Resolve an absolute or project-relative stored image path."""
        if not stored_path:
            return None

        path = Path(stored_path)
        if path.is_absolute():
            return str(path) if path.exists() else None

        if self.project_root:
            candidate = self.project_root / path
            if candidate.exists():
                return str(candidate.resolve())

        legacy_candidate = LEGACY_SAVE_FILE.parent / path
        if legacy_candidate.exists():
            return str(legacy_candidate.resolve())

        return None

    def _populate_from_data(self, data):
        """Rebuild canvas nodes and edges from parsed document data."""
        saved_nodes = data.get("nodes", [])
        saved_connections = data.get("connections", [])

        for item in saved_nodes:
            if not isinstance(item, dict):
                continue

            image_path = self._resolve_image_path(item.get("image_path"))
            node = self._new_node(
                kind=item.get("kind", "note"),
                title=item.get("title"),
                body=item.get("body", ""),
                image_path=image_path,
                pos=(item.get("x", 0), item.get("y", 0)),
                node_id=item.get("id"),
            )
            if item.get("tags") and hasattr(node, "set_tags"):
                node.set_tags(item["tags"])
            if item.get("accent_color") and hasattr(node, "set_accent_color"):
                node.set_accent_color(item["accent_color"])
            if item.get("locked") and hasattr(node, "set_locked"):
                node.set_locked(item["locked"])

        for item in saved_connections:
            if not isinstance(item, dict):
                continue

            source = self.nodes.get(item.get("source"))
            target = self.nodes.get(item.get("target"))

            if source and target and source is not target:
                self._create_edge(
                    source,
                    target,
                    source_port=item.get("source_port"),
                    target_port=item.get("target_port"),
                )

    def _load_document(self, path):
        """Load and display a .ns canvas document from disk."""
        path = Path(path).resolve()

        if path.suffix.lower() != DOCUMENT_EXTENSION or not path.is_file():
            return False

        if self.document_path == path:
            return True

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Invalid document format.")
            if not isinstance(data.get("nodes", []), list):
                raise ValueError("Invalid nodes data.")
            if not isinstance(data.get("connections", []), list):
                raise ValueError("Invalid connections data.")

        except (OSError, json.JSONDecodeError, ValueError) as error:
            QMessageBox.warning(self, "Document Load Error", str(error))
            return False

        if self.document_path is not None and not self.save_workspace():
            answer = QMessageBox.question(
                self,
                "Save Failed",
                "The current document could not be saved.\n"
                "Continue opening another document?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return False

        self.loading_document = True
        try:
            self._clear_canvas()
            self._populate_from_data(data)
            self.document_path = path

        except Exception as error:
            self._clear_canvas()
            QMessageBox.warning(self, "Document Error", str(error))
            return False
        finally:
            self.loading_document = False

        # Re-apply active code font to newly loaded code nodes
        self.apply_preferences(self._load_preferences(), save=False)

        self._reset_undo_history(set_baseline=True)
        self._update_document_title()
        self._set_status("Saved", "saved")
        return True

    # ==================================================
    # UNDO / REDO SYSTEM
    # ==================================================

    def _reset_undo_history(self, set_baseline=True):
        """Clear undo/redo stacks and optionally record the current baseline."""
        self._undo_stack.clear()
        self._redo_stack.clear()
        if set_baseline and self.document_path is not None:
            self._last_saved_snapshot = self._snapshot_json()
        else:
            self._last_saved_snapshot = None
        self._update_undo_buttons()

    def _push_undo_entry(self, snapshot_json):
        if self._undo_stack and self._undo_stack[-1] == snapshot_json:
            return
        self._undo_stack.append(snapshot_json)
        if len(self._undo_stack) > MAX_UNDO_STEPS:
            self._undo_stack.pop(0)

    def _record_undo_before_mutation(self):
        """Capture current document state before a structural canvas change."""
        if self.document_path is None or self.loading_document:
            return
        current = self._snapshot_json()
        if (
            self._last_saved_snapshot is not None
            and current != self._last_saved_snapshot
        ):
            self._push_undo_entry(self._last_saved_snapshot)
        self._push_undo_entry(current)
        self._redo_stack.clear()
        self._update_undo_buttons()

    def _sync_snapshot_baseline(self):
        if self.document_path is not None and not self.loading_document:
            self._last_saved_snapshot = self._snapshot_json()

    def _update_undo_buttons(self):
        can_undo = bool(self._undo_stack) or (
            self.document_path is not None
            and self._last_saved_snapshot is not None
            and self._snapshot_json() != self._last_saved_snapshot
        )
        if hasattr(self, "undo_btn"):
            self.undo_btn.setEnabled(can_undo)
        if hasattr(self, "redo_btn"):
            self.redo_btn.setEnabled(bool(self._redo_stack))

    def _restore_snapshot(self, snapshot_json):
        data = json.loads(snapshot_json)
        self.loading_document = True
        try:
            self._clear_canvas()
            self._populate_from_data(data)
        finally:
            self.loading_document = False

        self._last_saved_snapshot = snapshot_json
        self._update_undo_buttons()
        self._schedule_save()

    def undo(self):
        """Undo local text editing inside a card or restore previous canvas state."""
        if self.document_path is None:
            return

        if self.view.hasFocus():
            focus_item = self.view.scene().focusItem()
            if (
                isinstance(focus_item, QGraphicsTextItem)
                and focus_item.document().isUndoAvailable()
            ):
                focus_item.document().undo()
                return

        current = self._snapshot_json()
        if (
            self._last_saved_snapshot is not None
            and current != self._last_saved_snapshot
        ):
            self._redo_stack.append(current)
            self._restore_snapshot(self._last_saved_snapshot)
            self._set_status("Undone", "unsaved")
            return

        if not self._undo_stack:
            return

        target = self._undo_stack.pop()
        self._redo_stack.append(current)
        self._restore_snapshot(target)
        self._set_status("Undone", "unsaved")

    def redo(self):
        """Redo local text editing inside a card or reapply undone canvas state."""
        if self.document_path is None:
            return

        if self.view.hasFocus():
            focus_item = self.view.scene().focusItem()
            if (
                isinstance(focus_item, QGraphicsTextItem)
                and focus_item.document().isRedoAvailable()
            ):
                focus_item.document().redo()
                return

        if not self._redo_stack:
            return

        current = self._snapshot_json()
        target = self._redo_stack.pop()
        self._push_undo_entry(current)
        self._restore_snapshot(target)
        self._set_status("Redone", "unsaved")

    # ==================================================
    # COMMAND PALETTE & EXPORT
    # ==================================================

    def open_command_palette(self):
        """Open the searchable quick command palette (Ctrl+K)."""
        entries = []

        commands = [
            ("New Note", "Command", "note", "#c5c5d4", "add card text", self.add_note),
            ("New Code Snippet", "Command", "code", "#7ea6e0", "add script code", self.add_code),
            ("Import Image", "Command", "image", "#b598d6", "add reference img", self.add_image),
            ("Open Settings", "Command", "search", "#9da2b8", "theme font grid prefs ctrl+,", self.open_settings),
            ("Toggle Explorer Sidebar", "Command", "sidebar", "#9da2b8", "hide show folder ctrl+b", self.toggle_sidebar),
            ("Fit Canvas View", "Command", "maximize", "#9da2b8", "center zoom frame", self.fit_canvas_view),
            ("Reset Zoom (100%)", "Command", "search", "#9da2b8", "zoom", self._reset_zoom),
            ("Save Canvas", "Command", "save", "#8fd3a8", "ctrl+s", self.save_workspace),
            ("Export as PNG...", "Export", "export", "#9da2b8", "image screenshot render", self.export_png),
            ("Export JSON Copy...", "Export", "export", "#9da2b8", "ns backup", self.export_json),
            ("New Canvas (.ns)", "Project", "plus", "#d8dae5", "create board", lambda: self.create_canvas()),
            ("New Project...", "Project", "folder", "#8f94ab", "create workspace", self.create_project),
            ("Open Project...", "Project", "folder-open", "#8f94ab", "switch workspace", self.choose_project),
        ]
        for label, category, icon, color, keywords, cb in commands:
            entries.append(
                {
                    "label": label,
                    "category": category,
                    "icon": icon,
                    "color": color,
                    "keywords": keywords,
                    "callback": cb,
                }
            )

        for node in self.nodes.values():
            title = node.title_item.toPlainText().strip() or f"Untitled {node.kind}"
            body = node.body_item.toPlainText().strip()[:80]
            color_map = {"note": "#c5c5d4", "code": "#7ea6e0", "image": "#b598d6"}
            icon_map = {"note": "note", "code": "code", "image": "image"}
            entries.append(
                {
                    "label": title,
                    "category": f"Node · {node.kind.upper()}",
                    "icon": icon_map.get(node.kind, "note"),
                    "color": color_map.get(node.kind, "#c5c5d4"),
                    "keywords": body,
                    "callback": lambda n=node: self._focus_node(n),
                }
            )

        if self.project_root is not None and self.project_root.is_dir():
            for ns_file in sorted(self.project_root.rglob(f"*{DOCUMENT_EXTENSION}")):
                if PROJECT_METADATA_DIR in ns_file.parts:
                    continue
                rel = ns_file.relative_to(self.project_root).as_posix()
                entries.append(
                    {
                        "label": ns_file.stem,
                        "category": f"Canvas · {rel}",
                        "icon": "note",
                        "color": "#e6e7f0",
                        "keywords": rel,
                        "callback": lambda p=ns_file: self._load_document(p),
                    }
                )

        palette = CommandPaletteDialog(entries, parent=self)
        if palette.exec() == QDialog.Accepted:
            palette.run_selected()

    def _focus_node(self, node):
        try:
            self.view.scene().clearSelection()
            node.setSelected(True)
            self.view.centerOn(node)
        except RuntimeError:
            pass

    def _show_export_menu(self):
        menu = QMenu(self)
        png_action = menu.addAction(
            get_icon("image", "#c8cbd8", "#ffffff", 15), "Export Canvas as PNG..."
        )
        json_action = menu.addAction(
            get_icon("file", "#c8cbd8", "#ffffff", 15), "Export JSON Copy (.ns)..."
        )
        menu.addSeparator()
        open_dir_action = menu.addAction(
            get_icon("folder-open", "#c8cbd8", "#ffffff", 15), "Open Project Folder"
        )
        open_dir_action.setEnabled(self.project_root is not None)

        chosen = menu.exec(
            self.export_btn.mapToGlobal(self.export_btn.rect().bottomLeft())
        )
        if chosen == png_action:
            self.export_png()
        elif chosen == json_action:
            self.export_json()
        elif chosen == open_dir_action:
            self._open_project_in_explorer()

    def _show_project_menu(self):
        menu = QMenu(self)
        new_proj = menu.addAction(
            get_icon("plus", "#c8cbd8", "#ffffff", 15), "New Project..."
        )
        open_proj = menu.addAction(
            get_icon("folder-open", "#c8cbd8", "#ffffff", 15), "Open Project..."
        )
        menu.addSeparator()
        save_now = menu.addAction(
            get_icon("save", "#c8cbd8", "#ffffff", 15), "Save Canvas (Ctrl+S)"
        )
        save_now.setEnabled(self.document_path is not None)

        chosen = menu.exec(
            self.project_btn.mapToGlobal(self.project_btn.rect().bottomLeft())
        )
        if chosen == new_proj:
            self.create_project()
        elif chosen == open_proj:
            self.choose_project()
        elif chosen == save_now:
            self.save_workspace()

    def _show_navigator_add_menu(self):
        menu = QMenu(self)
        new_canvas = menu.addAction(
            get_icon("note", "#e6e7f0", "#ffffff", 15), "New Canvas (.ns)"
        )
        new_file = menu.addAction(
            get_icon("file", "#b8bac8", "#ffffff", 15), "New File"
        )
        new_folder = menu.addAction(
            get_icon("folder", "#8f94ab", "#ffffff", 15), "New Folder"
        )
        menu.addSeparator()
        refresh = menu.addAction(
            get_icon("refresh", "#9da2b8", "#ffffff", 15), "Refresh Explorer"
        )
        delete_item = menu.addAction(
            get_icon("trash", "#e08e99", "#ffb8c2", 15), "Delete Selected Item"
        )
        delete_item.setEnabled(self.explorer.currentIndex().isValid())

        chosen = menu.exec(
            self.nav_add_btn.mapToGlobal(self.nav_add_btn.rect().bottomLeft())
        )
        if chosen == new_canvas:
            self.create_canvas()
        elif chosen == new_file:
            self.create_file()
        elif chosen == new_folder:
            self.create_folder()
        elif chosen == refresh:
            self.refresh_explorer()
        elif chosen == delete_item:
            self._delete_selected_explorer_item()

    def export_png(self):
        """Render the current canvas bounding box to a high-DPI PNG image."""
        if not self.nodes:
            QMessageBox.information(
                self, "Empty Canvas", "Add at least one node before exporting."
            )
            return

        default_name = (
            f"{self.document_path.stem}.png"
            if self.document_path is not None
            else "nexus-canvas.png"
        )
        target_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Canvas as PNG",
            str((self.project_root or Path.home()) / default_name),
            "PNG Image (*.png)",
        )
        if not target_path:
            return

        scene = self.view.scene()
        source_rect = scene.itemsBoundingRect().adjusted(-60, -60, 60, 60)
        scale = 2.0
        w = max(1, int(source_rect.width() * scale))
        h = max(1, int(source_rect.height() * scale))
        max_dim = 4096
        if max(w, h) > max_dim:
            clamp = max_dim / max(w, h)
            w = max(1, int(w * clamp))
            h = max(1, int(h * clamp))

        image = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        palette = get_theme_palette(self._load_preferences().get("theme", "Obsidian"))
        image.fill(QColor(palette["canvas_bg"]))

        selected = list(scene.selectedItems())
        scene.clearSelection()

        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        scene.render(painter, QRectF(0, 0, w, h), source_rect)
        painter.end()

        for item in selected:
            try:
                item.setSelected(True)
            except RuntimeError:
                pass

        if image.save(target_path, "PNG"):
            self._set_status(f"Exported {Path(target_path).name}", "saved")
        else:
            QMessageBox.warning(self, "Export Failed", "Could not save PNG image.")

    def export_json(self):
        """Save a standalone copy of the serialized canvas document."""
        if self.document_path is None:
            QMessageBox.information(
                self, "No Canvas", "Open or create a canvas first."
            )
            return

        default_name = f"{self.document_path.stem}_export{DOCUMENT_EXTENSION}"
        target_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export JSON Copy",
            str((self.project_root or Path.home()) / default_name),
            f"Nexus Canvas (*{DOCUMENT_EXTENSION});;JSON (*.json)",
        )
        if not target_path:
            return

        try:
            Path(target_path).write_text(
                json.dumps(self._serialize_document(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            self._set_status(f"Exported {Path(target_path).name}", "saved")
        except OSError as error:
            QMessageBox.warning(self, "Export Failed", str(error))

    # ==================================================
    # EXPLORER & FILESYSTEM HELPERS
    # ==================================================

    def _setup_explorer(self):
        self._icon_provider = NexusIconProvider()
        self.explorer_model = QFileSystemModel(self)
        self.explorer_model.setIconProvider(self._icon_provider)
        self.explorer_model.setFilter(QDir.AllEntries | QDir.NoDotAndDotDot)
        self.explorer_model.setReadOnly(True)
        self.explorer_model.setRootPath("")

    def refresh_explorer(self):
        """Refresh the QFileSystemModel root index for the active project."""
        if self.project_root is None or not hasattr(self, "explorer"):
            return

        self.explorer_model.setRootPath(str(self.project_root))
        self.explorer.setRootIndex(self.explorer_model.index(str(self.project_root)))

    def _resolve_target_folder(self, target_folder=None):
        if self.project_root is None:
            return None

        folder = (
            Path(target_folder).resolve()
            if target_folder
            else self.project_root.resolve()
        )
        if folder.exists() and folder.is_file():
            folder = folder.parent.resolve()

        if not folder.is_dir() or not self._is_within_project(folder):
            return None

        return folder

    def _is_within_project(self, candidate):
        if self.project_root is None:
            return False
        return self._path_contains(self.project_root, candidate)

    @staticmethod
    def _path_exists_ci(folder, name):
        folder = Path(folder)
        if not folder.is_dir():
            return False
        target_lower = name.lower()
        try:
            return any(
                entry.name.lower() == target_lower for entry in folder.iterdir()
            )
        except OSError:
            return False

    @staticmethod
    def _find_matching_entry_ci(folder, name):
        folder = Path(folder)
        if not folder.is_dir():
            return None
        target_lower = name.lower()
        try:
            for entry in folder.iterdir():
                if entry.name.lower() == target_lower:
                    return entry
        except OSError:
            return None
        return None

    @classmethod
    def _name_taken_ci(cls, folder, filename, ignore_path=None):
        folder = Path(folder)
        match = cls._find_matching_entry_ci(folder, filename)
        if match is None:
            return False

        if ignore_path is not None:
            try:
                if match.resolve() == Path(ignore_path).resolve():
                    return False
            except OSError:
                pass

        return True

    @staticmethod
    def _clean_name(name):
        if not isinstance(name, str):
            return ""
        cleaned = name.strip()
        if not cleaned or cleaned in (".", ".."):
            return ""
        if Path(cleaned).name != cleaned:
            return ""
        for char in '<>:/\\|?*':
            cleaned = cleaned.replace(char, "_")
        cleaned = cleaned.rstrip(". ")
        if not cleaned or cleaned in (".", ".."):
            return ""
        return cleaned

    @classmethod
    def _unique_name(cls, folder, filename, ignore_path=None):
        folder = Path(folder)
        if not cls._name_taken_ci(folder, filename, ignore_path=ignore_path):
            return filename

        source = Path(filename)
        stem = source.stem or "Item"
        suffix = source.suffix
        number = 2

        while True:
            candidate_name = f"{stem} {number}{suffix}"
            if not cls._name_taken_ci(
                folder, candidate_name, ignore_path=ignore_path
            ):
                return candidate_name
            number += 1

    def _ask_unique_name(
        self,
        title,
        label,
        folder,
        default_name,
        required_suffix=None,
        ignore_path=None,
    ):
        folder = Path(folder)
        suggested = self._unique_name(
            folder, default_name, ignore_path=ignore_path
        )

        while True:
            name, accepted = QInputDialog.getText(
                self,
                title,
                label,
                text=suggested,
            )

            if not accepted:
                return None

            cleaned = self._clean_name(name)
            if not cleaned:
                QMessageBox.warning(
                    self,
                    "Invalid Name",
                    "Please enter a valid name without path separators or reserved characters.",
                )
                suggested = self._unique_name(
                    folder,
                    default_name,
                    ignore_path=ignore_path,
                )
                continue

            if required_suffix and not cleaned.lower().endswith(
                required_suffix.lower()
            ):
                cleaned = f"{cleaned}{required_suffix}"

            candidate = folder / cleaned
            if not self._is_within_project(candidate):
                QMessageBox.warning(
                    self,
                    "Invalid Path",
                    "The resulting path is outside the project folder.",
                )
                continue

            if not self._name_taken_ci(folder, cleaned, ignore_path=ignore_path):
                return cleaned

            suggested = self._unique_name(
                folder, cleaned, ignore_path=ignore_path
            )
            answer = QMessageBox.question(
                self,
                "Name Already Exists",
                f"'{cleaned}' already exists.\n\n"
                f"Use the available name '{suggested}' instead?",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
                QMessageBox.Yes,
            )

            if answer == QMessageBox.Yes:
                return suggested
            if answer == QMessageBox.Cancel:
                return None

    def create_folder(self, target_folder=None):
        """Create a new subfolder inside the project."""
        folder = self._resolve_target_folder(target_folder)
        if folder is None:
            return

        name = self._ask_unique_name(
            "New Folder",
            "Folder name:",
            folder,
            DEFAULT_FOLDER_NAME,
        )
        if name is None:
            return

        destination = folder / name
        if not self._is_within_project(destination):
            return

        try:
            destination.mkdir()
            self.refresh_explorer()
        except OSError as error:
            QMessageBox.warning(self, "Create Folder Failed", str(error))

    def create_file(self, target_folder=None):
        """Create a new file (or .ns canvas if extension matches) in the project."""
        folder = self._resolve_target_folder(target_folder)
        if folder is None:
            return

        name = self._ask_unique_name(
            "New File",
            "File name:",
            folder,
            DEFAULT_FILE_NAME,
        )
        if name is None:
            return

        target = folder / name
        if not self._is_within_project(target):
            return

        try:
            if target.suffix.lower() == DOCUMENT_EXTENSION:
                target.write_text(
                    json.dumps(
                        {
                            "version": 1,
                            "application": "Nexus Workspace",
                            "nodes": [],
                            "connections": [],
                        },
                        indent=2,
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
            else:
                target.touch(exist_ok=False)
        except OSError as error:
            QMessageBox.warning(self, "Create File Failed", str(error))
            return

        self.refresh_explorer()

        if target.suffix.lower() == DOCUMENT_EXTENSION:
            self._load_document(target)

    def _explorer_path(self, index):
        if not index.isValid():
            return None
        return Path(self.explorer_model.filePath(index))

    def _open_explorer_file(self, path):
        path = Path(path).resolve()
        if path.suffix.lower() == DOCUMENT_EXTENSION:
            self._load_document(path)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _explorer_double_clicked(self, index):
        path = self._explorer_path(index)
        if path is not None and path.is_file():
            self._open_explorer_file(path)

    def _explorer_context_menu(self, position):
        index = self.explorer.indexAt(position)
        path = (
            self._explorer_path(index) if index.isValid() else self.project_root
        )
        if path is None:
            return

        target_folder = path.parent if path.is_file() else path

        menu = QMenu(self)
        new_canvas_action = menu.addAction(
            get_icon("note", "#e6e7f0", "#ffffff", 15), "New Canvas"
        )
        new_file_action = menu.addAction(
            get_icon("file", "#b8bac8", "#ffffff", 15), "New File"
        )
        new_folder_action = menu.addAction(
            get_icon("folder", "#8f94ab", "#ffffff", 15), "New Folder"
        )
        menu.addSeparator()
        open_action = menu.addAction("Open") if path.is_file() else None
        rename_action = menu.addAction("Rename")
        delete_action = menu.addAction(
            get_icon("trash", "#e08e99", "#ffb8c2", 15), "Delete"
        )

        selected = menu.exec(self.explorer.viewport().mapToGlobal(position))

        if selected == new_canvas_action:
            self.create_canvas(target_folder)
        elif selected == new_file_action:
            self.create_file(target_folder)
        elif selected == new_folder_action:
            self.create_folder(target_folder)
        elif selected == open_action and path.is_file():
            self._open_explorer_file(path)
        elif selected == rename_action:
            self._rename_path(path)
        elif selected == delete_action:
            self._delete_path(path)

    def _rename_path(self, path):
        if self.project_root is None:
            return

        path = Path(path).resolve()
        if path == self.project_root or not self._is_within_project(path):
            return

        required_suffix = (
            DOCUMENT_EXTENSION
            if path.is_file() and path.suffix.lower() == DOCUMENT_EXTENSION
            else None
        )

        new_name = self._ask_unique_name(
            "Rename",
            "New name:",
            path.parent,
            path.name,
            required_suffix=required_suffix,
            ignore_path=path,
        )
        if new_name is None or new_name == path.name:
            return

        target = path.with_name(new_name)
        if not self._is_within_project(target):
            QMessageBox.warning(
                self,
                "Invalid Path",
                "Target path is outside the project folder.",
            )
            return

        if self.document_path is not None and self._path_contains(
            path, self.document_path
        ):
            if not self.save_workspace():
                return

        old_document = self.document_path

        try:
            self._move_entry(path, target)
            if old_document is not None and self._path_contains(
                path, old_document
            ):
                relative = old_document.relative_to(path)
                self.document_path = (target / relative).resolve()
                self._update_document_title()
            self.refresh_explorer()
            self._set_status(f"Renamed to {target.name}", "saved")
        except OSError as error:
            QMessageBox.warning(self, "Rename Failed", str(error))

    @staticmethod
    def _path_contains(parent, child):
        try:
            Path(child).resolve().relative_to(Path(parent).resolve())
            return True
        except (ValueError, OSError):
            return False

    def _update_breadcrumb(self):
        if self.project_root is None:
            self.breadcrumb_label.setText("No project open")
            return

        proj = self.project_root.name
        if self.document_path is not None:
            self.breadcrumb_label.setText(f"{proj}  /  {self.document_path.stem}")
        else:
            self.breadcrumb_label.setText(proj)

    def _update_document_title(self):
        if self.document_path is not None and self.project_root is not None:
            self.setWindowTitle(
                f"{self.document_path.name} - "
                f"{self.project_root.name} - Nexus Workspace"
            )
        elif self.project_root is not None:
            self.setWindowTitle(f"{self.project_root.name} - Nexus Workspace")
        self._update_breadcrumb()

    def _delete_path(self, path):
        if self.project_root is None:
            return

        path = Path(path).resolve()
        if path == self.project_root or not self._is_within_project(path):
            QMessageBox.warning(
                self,
                "Cannot Delete",
                "The project root cannot be deleted from Explorer.",
            )
            return

        if self.document_path is not None and self._path_contains(
            path, self.document_path
        ):
            QMessageBox.warning(
                self,
                "Cannot Delete",
                "The active document or its parent folder cannot be deleted while open.",
            )
            return

        item_type = (
            "folder and all of its contents" if path.is_dir() else "file"
        )
        answer = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Delete {item_type} '{path.name}' permanently?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            self.refresh_explorer()
            self._set_status(f"Deleted {path.name}", "saved")
        except OSError as error:
            QMessageBox.warning(self, "Delete Failed", str(error))

    # ==================================================
    # DRAG AND DROP (MOVE + CONFLICT HANDLING)
    # ==================================================

    @staticmethod
    def _move_entry(source, destination):
        source = Path(source)
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(destination))

    def _drop_paths(self, source_paths, target_path):
        """Move dragged Explorer items into the destination folder with conflict prompts."""
        if self.project_root is None:
            return False

        destination = self._resolve_target_folder(target_path)
        if destination is None:
            return False

        moved_any = False
        active_doc_moved = False

        for raw_source in source_paths:
            source = Path(raw_source).resolve()

            if not source.exists():
                continue

            if source == self.project_root or not self._is_within_project(
                source
            ):
                QMessageBox.warning(
                    self,
                    "Invalid Move",
                    f"Cannot move '{source.name}' outside the project folder.",
                )
                continue

            if source == destination or self._path_contains(source, destination):
                QMessageBox.warning(
                    self,
                    "Invalid Move",
                    f"Cannot move '{source.name}' into itself or one of its subfolders.",
                )
                continue

            if source.parent.resolve() == destination:
                continue

            if self.document_path is not None and self._path_contains(
                source, self.document_path
            ):
                if not self.save_workspace():
                    continue

            existing_match = self._find_matching_entry_ci(
                destination, source.name
            )
            target = (
                existing_match.resolve()
                if existing_match is not None
                else (destination / source.name)
            )

            try:
                outcome = self._move_item_with_conflicts(source, target)
                if outcome == "cancel":
                    break
                if outcome in ("moved", "merged"):
                    moved_any = True
                    if self.document_path is not None and self._path_contains(
                        destination, self.document_path
                    ):
                        active_doc_moved = True
            except OSError as error:
                QMessageBox.warning(
                    self,
                    "Move Failed",
                    f"Could not move '{source.name}'.\n\n{error}",
                )

        if moved_any:
            self.refresh_explorer()
            if active_doc_moved and self.document_path is not None:
                self.save_workspace()
            self._set_status("Items moved", "saved")

        return moved_any

    def _move_item_with_conflicts(self, source, target):
        source = Path(source).resolve()
        target = Path(target).resolve()

        if not target.exists():
            self._move_entry(source, target)
            self._update_active_document_after_move(source, target)
            return "moved"

        if source.is_dir() and target.is_dir():
            choice = self._ask_folder_conflict(source, target)
            if choice == "cancel":
                return "cancel"
            if choice == "skip":
                return "skipped"

            if choice == "keep":
                alternate = self._unique_name(
                    target.parent, source.name, ignore_path=source
                )
                new_target = (target.parent / alternate).resolve()
                self._move_entry(source, new_target)
                self._update_active_document_after_move(source, new_target)
                return "moved"

            any_child_moved = False
            remaining_errors = []

            for child in list(source.iterdir()):
                child_resolved = child.resolve()
                existing_child = self._find_matching_entry_ci(
                    target, child_resolved.name
                )
                child_target = (
                    existing_child.resolve()
                    if existing_child is not None
                    else (target / child_resolved.name).resolve()
                )

                try:
                    child_result = self._move_item_with_conflicts(
                        child_resolved, child_target
                    )
                    if child_result == "cancel":
                        return "cancel"
                    if child_result in ("moved", "merged"):
                        any_child_moved = True
                except OSError as error:
                    remaining_errors.append(f"{child_resolved.name}: {error}")

            try:
                if source.exists() and not any(source.iterdir()):
                    source.rmdir()
            except OSError:
                pass

            if remaining_errors:
                raise OSError("\n".join(remaining_errors))

            return "merged" if any_child_moved else "skipped"

        choice = self._ask_file_conflict(source, target)
        if choice == "cancel":
            return "cancel"
        if choice == "skip":
            return "skipped"

        if choice == "keep":
            alternate = self._unique_name(
                target.parent, source.name, ignore_path=source
            )
            new_target = (target.parent / alternate).resolve()
            self._move_entry(source, new_target)
            self._update_active_document_after_move(source, new_target)
            return "moved"

        if choice == "replace":
            if self.document_path is not None and self._path_contains(
                target, self.document_path
            ):
                QMessageBox.warning(
                    self,
                    "Cannot Replace Active Document",
                    "The destination contains or matches the currently open document.\n"
                    "Choose Keep Both or Skip instead.",
                )
                return "skipped"

            confirm = QMessageBox.question(
                self,
                "Confirm Replace",
                f"Replace existing '{target.name}' at:\n{target}?\n\n"
                "This action cannot be undone.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if confirm != QMessageBox.Yes:
                return "skipped"

            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()

            self._move_entry(source, target)
            self._update_active_document_after_move(source, target)
            return "moved"

        return "skipped"

    def _ask_folder_conflict(self, source, target):
        box = QMessageBox(self)
        box.setWindowTitle("Folder Conflict")
        box.setText(f"Folder '{target.name}' already exists in the destination.")
        box.setInformativeText(
            "Merge combines contents recursively. Keep Both moves the folder with a new name."
        )

        merge_button = box.addButton("Merge", QMessageBox.AcceptRole)
        keep_button = box.addButton("Keep Both", QMessageBox.ActionRole)
        skip_button = box.addButton("Skip", QMessageBox.DestructiveRole)
        box.addButton("Cancel", QMessageBox.RejectRole)

        box.setDefaultButton(merge_button)
        box.exec()

        clicked = box.clickedButton()
        if clicked == merge_button:
            return "merge"
        if clicked == keep_button:
            return "keep"
        if clicked == skip_button:
            return "skip"
        return "cancel"

    def _ask_file_conflict(self, source, target):
        box = QMessageBox(self)
        box.setWindowTitle("File Conflict")
        box.setText(f"'{target.name}' already exists in the destination.")
        box.setInformativeText(
            "Choose Replace to overwrite after confirmation, Keep Both for a new name, or Skip."
        )

        replace_button = box.addButton("Replace", QMessageBox.DestructiveRole)
        keep_button = box.addButton("Keep Both", QMessageBox.AcceptRole)
        skip_button = box.addButton("Skip", QMessageBox.ActionRole)
        box.addButton("Cancel", QMessageBox.RejectRole)

        box.setDefaultButton(keep_button)
        box.exec()

        clicked = box.clickedButton()
        if clicked == replace_button:
            return "replace"
        if clicked == keep_button:
            return "keep"
        if clicked == skip_button:
            return "skip"
        return "cancel"

    def _update_active_document_after_move(self, old_path, new_path):
        if self.document_path is None:
            return

        old_resolved = Path(old_path).resolve()
        new_resolved = Path(new_path).resolve()
        active = self.document_path.resolve()

        if old_resolved == active:
            self.document_path = new_resolved
            self._update_document_title()
        elif self._path_contains(old_resolved, active):
            relative = active.relative_to(old_resolved)
            self.document_path = (new_resolved / relative).resolve()
            self._update_document_title()

    # ==================================================
    # UI BUILD (QUIET UI, LIVING CANVAS)
    # ==================================================

    def _build_ui(self):
        """Construct the topbar, collapsible sidebar, canvas host, and floating overlays."""
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- SLIM TOPBAR ----
        top = QWidget()
        top.setObjectName("topbar")
        top.setFixedHeight(48)
        bar = QHBoxLayout(top)
        bar.setContentsMargins(12, 0, 14, 0)
        bar.setSpacing(10)

        self.sidebar_toggle_btn = QPushButton()
        self.sidebar_toggle_btn.setObjectName("topbarIconBtn")
        self.sidebar_toggle_btn.setFixedSize(30, 30)
        self.sidebar_toggle_btn.setCheckable(True)
        self.sidebar_toggle_btn.setChecked(True)
        self.sidebar_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.sidebar_toggle_btn.setToolTip("Toggle Navigator (Ctrl+B)")
        self._set_btn_icon(self.sidebar_toggle_btn, "sidebar", "#969ab0", "#ffffff", 16)
        self.sidebar_toggle_btn.clicked.connect(self.toggle_sidebar)
        bar.addWidget(self.sidebar_toggle_btn)

        # Title + Saved dot + Breadcrumb stack
        title_box = QWidget()
        title_layout = QVBoxLayout(title_box)
        title_layout.setContentsMargins(0, 6, 0, 6)
        title_layout.setSpacing(1)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)

        brand = QLabel("NexusWorkspace")
        brand.setObjectName("brandLabel")
        title_row.addWidget(brand)

        self.status_dot = QFrame()
        self.status_dot.setObjectName("statusDot")
        self.status_dot.setProperty("state", "saved")
        title_row.addWidget(self.status_dot)

        self.status_text = QLabel("Saved")
        self.status_text.setObjectName("statusText")
        self.status_text.setProperty("state", "saved")
        title_row.addWidget(self.status_text)
        title_row.addStretch()

        self.breadcrumb_label = QLabel("No project open")
        self.breadcrumb_label.setObjectName("breadcrumbLabel")

        title_layout.addLayout(title_row)
        title_layout.addWidget(self.breadcrumb_label)
        bar.addWidget(title_box)

        bar.addStretch()

        # Center controls: Undo | Redo | Search
        self.undo_btn = QPushButton()
        self.undo_btn.setObjectName("topbarIconBtn")
        self.undo_btn.setFixedSize(30, 30)
        self.undo_btn.setCursor(Qt.PointingHandCursor)
        self.undo_btn.setToolTip("Undo (Ctrl+Z)")
        self._set_btn_icon(self.undo_btn, "undo", "#9da1b8", "#ffffff", 16)
        self.undo_btn.clicked.connect(self.undo)
        bar.addWidget(self.undo_btn)

        self.redo_btn = QPushButton()
        self.redo_btn.setObjectName("topbarIconBtn")
        self.redo_btn.setFixedSize(30, 30)
        self.redo_btn.setCursor(Qt.PointingHandCursor)
        self.redo_btn.setToolTip("Redo (Ctrl+Y)")
        self._set_btn_icon(self.redo_btn, "redo", "#9da1b8", "#ffffff", 16)
        self.redo_btn.clicked.connect(self.redo)
        bar.addWidget(self.redo_btn)

        top_sep = QFrame()
        top_sep.setObjectName("topbarSeparator")
        top_sep.setFixedSize(1, 20)
        bar.addWidget(top_sep)

        self.search_btn = QPushButton()
        self.search_btn.setObjectName("topbarIconBtn")
        self.search_btn.setFixedSize(30, 30)
        self.search_btn.setCursor(Qt.PointingHandCursor)
        self.search_btn.setToolTip("Quick Search & Commands (Ctrl+K)")
        self._set_btn_icon(self.search_btn, "search", "#9da1b8", "#ffffff", 16)
        self.search_btn.clicked.connect(self.open_command_palette)
        bar.addWidget(self.search_btn)

        bar.addStretch()

        # Right controls: Project | Settings | Export
        self.project_btn = QPushButton("Project")
        self.project_btn.setObjectName("ghostButton")
        self.project_btn.setCursor(Qt.PointingHandCursor)
        self.project_btn.setToolTip("Project actions (New / Open / Save)")
        self._set_btn_icon(self.project_btn, "folder", "#a8adc2", "#ffffff", 15)
        self.project_btn.clicked.connect(self._show_project_menu)
        bar.addWidget(self.project_btn)

        self.settings_btn = QPushButton("Settings")
        self.settings_btn.setObjectName("ghostButton")
        self.settings_btn.setCursor(Qt.PointingHandCursor)
        self.settings_btn.setToolTip("Open Settings (Ctrl+,)")
        self.settings_btn.clicked.connect(self.open_settings)
        bar.addWidget(self.settings_btn)

        self.export_btn = QPushButton("Export")
        self.export_btn.setObjectName("exportButton")
        self.export_btn.setCursor(Qt.PointingHandCursor)
        self.export_btn.setToolTip("Export Canvas (PNG / JSON)")
        self._set_btn_icon(self.export_btn, "export", "#e4e6f0", "#ffffff", 14)
        self.export_btn.clicked.connect(self._show_export_menu)
        bar.addWidget(self.export_btn)

        root.addWidget(top)

        # ---- MAIN SPLITTER ----
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(3)
        self.splitter.splitterMoved.connect(self._on_splitter_moved)

        # ---- COLLAPSIBLE & RESIZABLE LEFT SIDEBAR ----
        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setMinimumWidth(SIDEBAR_MIN_W)
        self.sidebar.setMaximumWidth(SIDEBAR_MAX_W)

        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)

        header = QWidget()
        header.setObjectName("sidebarHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 10, 10, 10)
        header_layout.setSpacing(6)

        explorer_title = QLabel("NAVIGATOR")
        explorer_title.setObjectName("sidebarTitle")
        header_layout.addWidget(explorer_title)
        header_layout.addStretch()

        self.nav_add_btn = QPushButton()
        self.nav_add_btn.setObjectName("sidebarPlusBtn")
        self.nav_add_btn.setFixedSize(24, 24)
        self.nav_add_btn.setCursor(Qt.PointingHandCursor)
        self.nav_add_btn.setToolTip("New Canvas / File / Folder")
        self._set_btn_icon(self.nav_add_btn, "plus", "#a8adc2", "#ffffff", 14)
        self.nav_add_btn.clicked.connect(self._show_navigator_add_menu)
        header_layout.addWidget(self.nav_add_btn)

        sidebar_layout.addWidget(header)

        self.explorer = ExplorerTreeView()
        self.explorer.setObjectName("explorerTree")
        self.explorer.drop_handler = self._drop_paths
        self.explorer.setModel(self.explorer_model)
        self.explorer.setIconSize(QSize(15, 15))

        self.explorer.setHeaderHidden(True)
        self.explorer.hideColumn(1)
        self.explorer.hideColumn(2)
        self.explorer.hideColumn(3)

        self.explorer.setAnimated(True)
        self.explorer.setIndentation(16)
        self.explorer.setSortingEnabled(True)
        self.explorer.sortByColumn(0, Qt.AscendingOrder)
        self.explorer.setEditTriggers(QTreeView.NoEditTriggers)
        self.explorer.setContextMenuPolicy(Qt.CustomContextMenu)
        self.explorer.customContextMenuRequested.connect(
            self._explorer_context_menu
        )
        self.explorer.doubleClicked.connect(self._explorer_double_clicked)

        self.explorer.setDragEnabled(True)
        self.explorer.setAcceptDrops(True)
        self.explorer.setDropIndicatorShown(True)
        self.explorer.setDragDropMode(QAbstractItemView.DragDrop)
        self.explorer.setDefaultDropAction(Qt.MoveAction)

        sidebar_layout.addWidget(self.explorer, 1)
        self.splitter.addWidget(self.sidebar)

        # ---- CANVAS HOST (holds CanvasView + floating overlays) ----
        self.canvas_host = QWidget()
        host_layout = QVBoxLayout(self.canvas_host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(0)

        self.view = CanvasView(self)
        self.view.viewport().installEventFilter(self)
        host_layout.addWidget(self.view)

        self.canvas_host.installEventFilter(self)
        self.splitter.addWidget(self.canvas_host)
        self.splitter.setSizes(
            [self._sidebar_last_width, 1440 - self._sidebar_last_width]
        )

        root.addWidget(self.splitter, 1)

        # ---- FLOATING SELECTION BADGE (top-right inside canvas) ----
        self.selection_label = QLabel("0 selected", self.canvas_host)
        self.selection_label.setObjectName("selectionBadge")
        self.selection_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.selection_label.hide()

        # ---- FLOATING BOTTOM PILL DOCK ----
        self.floating_dock = QFrame(self.canvas_host)
        self.floating_dock.setObjectName("floatingDock")
        dock_layout = QHBoxLayout(self.floating_dock)
        dock_layout.setContentsMargins(8, 6, 8, 6)
        dock_layout.setSpacing(4)

        self.select_btn = self._dock_button("Select", "pointer", checkable=True)
        self.select_btn.setChecked(True)
        self.select_btn.clicked.connect(lambda: self._set_tool("select"))
        dock_layout.addWidget(self.select_btn)

        self.pan_btn = self._dock_button("Pan", "hand", checkable=True)
        self.pan_btn.clicked.connect(lambda: self._set_tool("pan"))
        dock_layout.addWidget(self.pan_btn)

        self.connect_button = self._dock_button("Connect", "connect", checkable=True)
        self.connect_button.setToolTip("Connect two nodes (Esc to cancel)")
        self.connect_button.clicked.connect(self.toggle_connect)
        dock_layout.addWidget(self.connect_button)

        dock_layout.addWidget(self._dock_sep())

        btn_note = self._dock_button("Note", "note", icon_color="#c5c5d4")
        btn_note.clicked.connect(self.add_note)
        dock_layout.addWidget(btn_note)

        btn_code = self._dock_button("Code", "code", icon_color="#7ea6e0")
        btn_code.clicked.connect(self.add_code)
        dock_layout.addWidget(btn_code)

        btn_image = self._dock_button("Image", "image", icon_color="#b598d6")
        btn_image.clicked.connect(self.add_image)
        dock_layout.addWidget(btn_image)

        dock_layout.addWidget(self._dock_sep())

        fit_btn = self._dock_button("Fit View", "maximize")
        fit_btn.setToolTip("Fit canvas items in view")
        fit_btn.clicked.connect(self.fit_canvas_view)
        dock_layout.addWidget(fit_btn)

        del_btn = QPushButton()
        del_btn.setObjectName("dockDangerButton")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setToolTip("Delete selected node(s) or connection(s)")
        self._set_btn_icon(del_btn, "trash", "#9e8a90", "#ffb8c2", 15)
        del_btn.clicked.connect(self.delete_selected)
        dock_layout.addWidget(del_btn)

        self.floating_dock.adjustSize()

        # ---- FLOATING ZOOM PILL (bottom-right inside canvas: 100%  −  +) ----
        self.zoom_pill = QFrame(self.canvas_host)
        self.zoom_pill.setObjectName("zoomPill")
        zoom_layout = QHBoxLayout(self.zoom_pill)
        zoom_layout.setContentsMargins(6, 4, 4, 4)
        zoom_layout.setSpacing(2)

        self.zoom_label_btn = QPushButton("100%")
        self.zoom_label_btn.setObjectName("zoomPercentBtn")
        self.zoom_label_btn.setCursor(Qt.PointingHandCursor)
        self.zoom_label_btn.setToolTip("Reset zoom to 100%")
        self.zoom_label_btn.clicked.connect(self._reset_zoom)
        zoom_layout.addWidget(self.zoom_label_btn)

        zoom_out_btn = QPushButton()
        zoom_out_btn.setObjectName("zoomBtn")
        zoom_out_btn.setFixedSize(26, 24)
        zoom_out_btn.setCursor(Qt.PointingHandCursor)
        self._set_btn_icon(zoom_out_btn, "minus", "#9da1b5", "#ffffff", 13)
        zoom_out_btn.clicked.connect(lambda: self._step_zoom(1 / 1.15))
        zoom_layout.addWidget(zoom_out_btn)

        zoom_in_btn = QPushButton()
        zoom_in_btn.setObjectName("zoomBtn")
        zoom_in_btn.setFixedSize(26, 24)
        zoom_in_btn.setCursor(Qt.PointingHandCursor)
        self._set_btn_icon(zoom_in_btn, "plus", "#9da1b5", "#ffffff", 13)
        zoom_in_btn.clicked.connect(lambda: self._step_zoom(1.15))
        zoom_layout.addWidget(zoom_in_btn)

        self.zoom_pill.adjustSize()

        self.setCentralWidget(central)

        # ---- SHORTCUTS ----
        save_action = QAction(self)
        save_action.setShortcut(QKeySequence.Save)
        save_action.triggered.connect(self.save_workspace)
        self.addAction(save_action)

        undo_action = QAction(self)
        undo_action.setShortcut(QKeySequence.Undo)
        undo_action.triggered.connect(self.undo)
        self.addAction(undo_action)

        redo_action = QAction(self)
        redo_action.setShortcut(QKeySequence.Redo)
        redo_action.triggered.connect(self.redo)
        self.addAction(redo_action)

        search_action = QAction(self)
        search_action.setShortcut(QKeySequence("Ctrl+K"))
        search_action.triggered.connect(self.open_command_palette)
        self.addAction(search_action)

        toggle_sidebar_action = QAction(self)
        toggle_sidebar_action.setShortcut(QKeySequence("Ctrl+B"))
        toggle_sidebar_action.triggered.connect(self.toggle_sidebar)
        self.addAction(toggle_sidebar_action)

        cancel_connect_action = QAction(self)
        cancel_connect_action.setShortcut(Qt.Key_Escape)
        cancel_connect_action.triggered.connect(self._exit_connect_mode)
        self.addAction(cancel_connect_action)

    # ==================================================
    # OVERLAY & ANIMATION HELPERS
    # ==================================================

    def _dock_button(self, text, icon_name, icon_color="#c8cbd8", checkable=False):
        btn = QPushButton(f" {text}")
        btn.setObjectName("dockButton")
        btn.setCheckable(checkable)
        btn.setCursor(Qt.PointingHandCursor)
        self._set_btn_icon(btn, icon_name, icon_color, "#ffffff", 15)
        return btn

    def _dock_sep(self):
        sep = QFrame()
        sep.setObjectName("dockSeparator")
        sep.setFixedSize(1, 20)
        return sep

    def _set_status(self, message, state="saved"):
        if hasattr(self, "status_text"):
            self.status_text.setText(message)
            self.status_text.setProperty("state", state)
            self.status_text.style().unpolish(self.status_text)
            self.status_text.style().polish(self.status_text)
        if hasattr(self, "status_dot"):
            self.status_dot.setProperty("state", state)
            self.status_dot.style().unpolish(self.status_dot)
            self.status_dot.style().polish(self.status_dot)

    def _reposition_overlays(self):
        """Anchor floating dock, zoom pill, and selection badge inside the canvas host."""
        if not hasattr(self, "canvas_host"):
            return
        w = self.canvas_host.width()
        h = self.canvas_host.height()

        self.floating_dock.adjustSize()
        dw = self.floating_dock.width()
        dh = self.floating_dock.height()
        self.floating_dock.move(max(12, (w - dw) // 2), max(12, h - dh - 18))
        self.floating_dock.raise_()

        self.zoom_pill.adjustSize()
        zw = self.zoom_pill.width()
        zh = self.zoom_pill.height()
        self.zoom_pill.move(max(12, w - zw - 18), max(12, h - zh - 18))
        self.zoom_pill.raise_()

        self.selection_label.adjustSize()
        sw = self.selection_label.width()
        self.selection_label.move(max(12, w - sw - 18), 16)
        self.selection_label.raise_()

    def eventFilter(self, obj, event):
        if obj is self.canvas_host and event.type() == QEvent.Resize:
            self._reposition_overlays()
        elif obj is self.view.viewport() and event.type() == QEvent.Wheel:
            QTimer.singleShot(0, self._sync_zoom_label)
        return super().eventFilter(obj, event)

    def _on_splitter_moved(self, pos, index):
        if self._sidebar_open and self.sidebar.width() >= SIDEBAR_MIN_W:
            self._sidebar_last_width = self.sidebar.width()
            self.settings.setValue("sidebar_width", self._sidebar_last_width)
        self._reposition_overlays()

    def toggle_sidebar(self):
        """Smoothly collapse or expand the left Navigator sidebar (Ctrl+B)."""
        if self._sidebar_anim is not None:
            self._sidebar_anim.stop()

        opening = not self._sidebar_open
        self._sidebar_open = opening
        self.sidebar_toggle_btn.setChecked(opening)

        start_w = self.sidebar.width()
        if opening:
            self.sidebar.setVisible(True)
            end_w = max(SIDEBAR_MIN_W, min(SIDEBAR_MAX_W, self._sidebar_last_width))
        else:
            if start_w >= SIDEBAR_MIN_W:
                self._sidebar_last_width = start_w
                self.settings.setValue("sidebar_width", self._sidebar_last_width)
            end_w = 0

        self.sidebar.setMinimumWidth(0)
        self.sidebar.setMaximumWidth(SIDEBAR_MAX_W)

        anim_min = QPropertyAnimation(self.sidebar, b"minimumWidth", self)
        anim_max = QPropertyAnimation(self.sidebar, b"maximumWidth", self)

        for anim in (anim_min, anim_max):
            anim.setDuration(220)
            anim.setStartValue(start_w)
            anim.setEndValue(end_w)
            anim.setEasingCurve(QEasingCurve.OutCubic)

        group = QParallelAnimationGroup(self)
        group.addAnimation(anim_min)
        group.addAnimation(anim_max)

        def _on_finished():
            if opening:
                self.sidebar.setMinimumWidth(SIDEBAR_MIN_W)
                self.sidebar.setMaximumWidth(SIDEBAR_MAX_W)
                self.splitter.setSizes(
                    [end_w, max(100, self.splitter.width() - end_w)]
                )
            else:
                self.sidebar.setVisible(False)
                self.sidebar.setMinimumWidth(0)
                self.sidebar.setMaximumWidth(0)
            self._reposition_overlays()

        group.finished.connect(_on_finished)
        anim_max.valueChanged.connect(lambda _: self._reposition_overlays())

        self._sidebar_anim = group
        group.start()

    # ==================================================
    # TOOLS & ZOOM
    # ==================================================

    def _set_tool(self, tool):
        """Switch active canvas interaction mode: 'select', 'pan', or 'connect'."""
        self._active_tool = tool
        self.select_btn.setChecked(tool == "select")
        self.pan_btn.setChecked(tool == "pan")
        self.connect_button.setChecked(tool == "connect")

        if tool == "connect":
            self.view.connect_mode = True
            self.pending_connection = None
            self.view.setDragMode(QGraphicsView.NoDrag)
            self.view.viewport().setCursor(Qt.CrossCursor)
            self._set_status("Select 2 nodes to connect", "unsaved")
        elif tool == "pan":
            self.view.connect_mode = False
            self.pending_connection = None
            self.view.setDragMode(QGraphicsView.ScrollHandDrag)
            self.view.viewport().setCursor(Qt.OpenHandCursor)
            self._restore_saved_status()
        else:
            self.view.connect_mode = False
            self.pending_connection = None
            self.view.setDragMode(QGraphicsView.RubberBandDrag)
            self.view.viewport().setCursor(Qt.ArrowCursor)
            self._restore_saved_status()

    def _restore_saved_status(self):
        if hasattr(self, "autosave") and self.autosave.isActive():
            self._set_status("Unsaved...", "unsaved")
        else:
            self._set_status("Saved", "saved")

    def _sync_zoom_label(self):
        if hasattr(self, "zoom_label_btn"):
            pct = int(round(self.view.transform().m11() * 100))
            self.zoom_label_btn.setText(f"{pct}%")

    def _step_zoom(self, factor):
        current = self.view.transform().m11()
        target = current * factor
        if 0.25 <= target <= 3.0:
            self.view.scale(factor, factor)
            self._sync_zoom_label()

    def _reset_zoom(self):
        self.view.resetTransform()
        self._sync_zoom_label()

    def fit_canvas_view(self):
        """Zoom and pan so all canvas items fit within the viewport."""
        if not self.nodes:
            self._reset_zoom()
            return
        rect = self.view.scene().itemsBoundingRect().adjusted(-80, -80, 80, 80)
        self.view.fitInView(rect, Qt.KeepAspectRatio)
        self._sync_zoom_label()

    def _delete_selected_explorer_item(self):
        index = self.explorer.currentIndex()
        if not index.isValid():
            return
        path = self._explorer_path(index)
        if path is not None:
            self._delete_path(path)

    def _exit_connect_mode(self):
        if not hasattr(self, "view"):
            return
        self._set_tool("select")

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
        node_id=None,
    ):
        """Create, place, and wire up a NodeItem on the active canvas."""
        node_id = node_id or uuid.uuid4().hex[:10]
        node = NodeItem(node_id, kind, title, body, image_path)
        self.view.scene().addItem(node)

        if pos is None:
            center = self.view.mapToScene(self.view.viewport().rect().center())
            offset = (len(self.nodes) % 6) * 24
            pos = (center.x() - 135 + offset, center.y() - 95 + offset)

        node.setPos(pos[0], pos[1])
        self.nodes[node_id] = node

        node.title_item.document().contentsChanged.connect(self._schedule_save)
        node.body_item.document().contentsChanged.connect(self._schedule_save)

        self._schedule_save()
        return node

    def add_note(self):
        """Add a new note node at the center of the viewport."""
        if self.document_path is None:
            QMessageBox.information(
                self, "No Canvas", "Create or open a canvas first."
            )
            return
        self._record_undo_before_mutation()
        self._new_node("note")
        self._sync_snapshot_baseline()

    def add_code(self):
        """Add a new code snippet node using the configured monospace font."""
        if self.document_path is None:
            QMessageBox.information(
                self, "No Canvas", "Create or open a canvas first."
            )
            return
        self._record_undo_before_mutation()
        node = self._new_node("code")
        prefs = self._load_preferences()
        code_family = load_custom_font(
            prefs.get("code_font_path", ""),
            prefs.get("code_font_family", "Consolas"),
        )
        node.body_item.setFont(QFont(code_family, int(prefs.get("code_font_size", 10))))
        node.update_geometry()
        self._sync_snapshot_baseline()

    def add_image(self):
        """Prompt for an image file, copy it into .nexus/assets, and add an image node."""
        if self.document_path is None or self.project_root is None:
            QMessageBox.information(
                self,
                "No Canvas",
                "Open a project and canvas first.",
            )
            return

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Image",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)",
        )
        if not path:
            return

        asset_dir = self.project_root / PROJECT_METADATA_DIR / PROJECT_ASSET_DIR

        try:
            asset_dir.mkdir(parents=True, exist_ok=True)
            source = Path(path)
            destination = asset_dir / f"{uuid.uuid4().hex[:8]}_{source.name}"
            shutil.copy2(source, destination)
        except OSError as error:
            QMessageBox.warning(self, "Import Failed", str(error))
            return

        self._record_undo_before_mutation()
        self._new_node(
            "image",
            title=source.stem,
            image_path=str(destination.resolve()),
        )
        self._sync_snapshot_baseline()

    # ==================================================
    # CONNECTION SYSTEM
    # ==================================================

    def toggle_connect(self):
        """Toggle click-to-connect tool mode."""
        if self._active_tool == "connect":
            self._set_tool("select")
        else:
            self._set_tool("connect")

    def _connect_click(self, node):
        if node is None:
            return

        if self.pending_connection is None:
            self.pending_connection = node
            self._set_status("Source picked — click target node", "unsaved")
            return

        source = self.pending_connection
        target = node
        self.pending_connection = None

        if source is target:
            return

        already_connected = any(
            (edge.source is source and edge.target is target)
            or (edge.source is target and edge.target is source)
            for edge in self.connections
        )
        if already_connected:
            return

        self._record_undo_before_mutation()
        self._create_edge(source, target)
        self._sync_snapshot_baseline()

        self._set_status("Connected", "unsaved")
        self._schedule_save()

    # ==================================================
    # DELETE NODE & CONNECTION
    # ==================================================

    def delete_selected(self):
        """Delete all currently selected nodes and their incident connections."""
        selected = self.view.scene().selectedItems()
        selected_nodes = [item for item in selected if isinstance(item, NodeItem)]
        selected_edges = [
            item for item in selected if isinstance(item, ConnectionItem)
        ]
        if not selected_nodes and not selected_edges:
            return

        self._record_undo_before_mutation()

        selected_ids = {node.node_id for node in selected_nodes}

        if (
            self.pending_connection is not None
            and self.pending_connection.node_id in selected_ids
        ):
            self.pending_connection = None

        edges_to_remove = set(selected_edges)
        for edge in self.connections:
            if (
                edge.source.node_id in selected_ids
                or edge.target.node_id in selected_ids
            ):
                edges_to_remove.add(edge)

        for edge in edges_to_remove:
            if hasattr(edge, "cleanup"):
                edge.cleanup()
            if edge in edge.source.edges:
                edge.source.edges.remove(edge)
            if edge in edge.target.edges:
                edge.target.edges.remove(edge)
            if edge.scene() is not None:
                self.view.scene().removeItem(edge)
            if edge in self.connections:
                self.connections.remove(edge)

        for node in selected_nodes:
            if node.scene() is not None:
                self.view.scene().removeItem(node)
            self.nodes.pop(node.node_id, None)

        self._sync_snapshot_baseline()
        self._schedule_save()

    # ==================================================
    # SELECTION, AUTOSAVE & FILE DROP
    # ==================================================

    def _selection_changed(self):
        selected = self.view.scene().selectedItems()
        count = len(
            [
                item
                for item in selected
                if isinstance(item, (NodeItem, ConnectionItem))
            ]
        )
        if count > 0:
            self.selection_label.setText(f"{count} selected")
            self.selection_label.show()
            self._reposition_overlays()
        else:
            self.selection_label.hide()

    def _schedule_save(self):
        """Debounce workspace saves when autosave is enabled."""
        if (
            hasattr(self, "autosave")
            and not self.loading_document
            and self.document_path is not None
        ):
            self._set_status("Unsaved...", "unsaved")
            self._update_undo_buttons()
            if self._autosave_enabled:
                self.autosave.start()

    def _handle_canvas_drop(self, file_paths, scene_pos):
        """Convert dropped image, code, or text files into canvas nodes."""
        if self.document_path is None or self.project_root is None:
            QMessageBox.information(
                self,
                "No Canvas",
                "Open a project and canvas first before dropping files.",
            )
            return

        asset_dir = self.project_root / PROJECT_METADATA_DIR / PROJECT_ASSET_DIR
        created = 0
        recorded_undo = False

        def _ensure_undo_recorded():
            nonlocal recorded_undo
            if not recorded_undo:
                self._record_undo_before_mutation()
                recorded_undo = True

        for idx, path in enumerate(file_paths):
            source = Path(path).resolve()
            if not source.is_file():
                continue

            ext = source.suffix.lower()
            drop_x = scene_pos.x() + (idx * 28)
            drop_y = scene_pos.y() + (idx * 28)

            if ext in IMAGE_EXTENSIONS:
                try:
                    if self._is_within_project(source):
                        image_path = str(source)
                    else:
                        asset_dir.mkdir(parents=True, exist_ok=True)
                        destination = (
                            asset_dir / f"{uuid.uuid4().hex[:8]}_{source.name}"
                        )
                        shutil.copy2(source, destination)
                        image_path = str(destination.resolve())
                except OSError as error:
                    QMessageBox.warning(self, "Import Failed", str(error))
                    continue

                _ensure_undo_recorded()
                self._new_node(
                    "image",
                    title=source.stem,
                    image_path=image_path,
                    pos=(drop_x, drop_y),
                )
                created += 1

            elif ext in CODE_EXTENSIONS:
                try:
                    content = source.read_text(
                        encoding="utf-8", errors="replace"
                    )
                except OSError as error:
                    QMessageBox.warning(self, "Read Failed", str(error))
                    continue

                _ensure_undo_recorded()
                self._new_node(
                    "code",
                    title=source.name,
                    body=content,
                    pos=(drop_x, drop_y),
                )
                created += 1

            elif ext in NOTE_EXTENSIONS:
                try:
                    content = source.read_text(
                        encoding="utf-8", errors="replace"
                    )
                except OSError as error:
                    QMessageBox.warning(self, "Read Failed", str(error))
                    continue

                _ensure_undo_recorded()
                self._new_node(
                    "note",
                    title=source.stem,
                    body=content,
                    pos=(drop_x, drop_y),
                )
                created += 1

        if created:
            self._sync_snapshot_baseline()
            self._set_status(f"Added {created} node(s)", "unsaved")

    # ==================================================
    # SETTINGS & PREFERENCES
    # ==================================================

    def _load_preferences(self) -> dict:
        """Read persisted user preferences from QSettings with defaults."""
        cfg = dict(DEFAULT_SETTINGS)
        for key, default in DEFAULT_SETTINGS.items():
            val = self.settings.value(f"prefs/{key}", default)
            if isinstance(default, bool):
                val = str(val).lower() in ("true", "1", "yes")
            elif isinstance(default, int):
                val = int(val)
            cfg[key] = val
        return cfg

    def _load_and_apply_preferences(self):
        cfg = self._load_preferences()
        self.apply_preferences(cfg, save=False)

    def open_settings(self):
        """Launch the Settings dialog (Ctrl+,) with live apply support."""
        dlg = SettingsDialog(self._load_preferences(), self)
        dlg.settings_changed.connect(
            lambda cfg: self.apply_preferences(cfg, save=True)
        )
        dlg.exec()

    def apply_preferences(self, cfg: dict, save: bool = True):
        """Apply theme, custom fonts, grid options, and autosave settings live."""
        if save:
            for key, val in cfg.items():
                self.settings.setValue(f"prefs/{key}", val)

        # 1. Global theme & UI font
        app = QApplication.instance()
        if app is not None:
            apply_theme(app, cfg)

        # 2. Autosave timer behavior
        self._autosave_enabled = bool(cfg.get("autosave_enabled", True))
        if hasattr(self, "autosave"):
            self.autosave.setInterval(int(cfg.get("autosave_interval", 1500)))
            if not self._autosave_enabled and self.autosave.isActive():
                self.autosave.stop()

        # 3. Canvas grid & background color
        if hasattr(self, "view") and self.view is not None:
            self.view.grid_style = cfg.get("grid_style", "dots")
            self.view.grid_size = int(cfg.get("grid_size", 28))
            palette = get_theme_palette(cfg.get("theme", "Obsidian"))
            self.view.setBackgroundBrush(QColor(palette["canvas_bg"]))
            self.view.viewport().update()

        # 4. Code font on all existing code nodes
        code_family = load_custom_font(
            cfg.get("code_font_path", ""),
            cfg.get("code_font_family", "Consolas"),
        )
        code_size = int(cfg.get("code_font_size", 10))
        if hasattr(self, "view") and self.view.scene() is not None:
            for item in self.view.scene().items():
                if isinstance(item, NodeItem) and item.kind == "code":
                    item.body_item.setFont(QFont(code_family, code_size))
                    item.update_geometry()

    # ==================================================
    # CLOSE
    # ==================================================

    def closeEvent(self, event):
        """Ensure active document is saved before closing the window."""
        self.save_workspace()
        event.accept()
